// Flask API endpoint - use relative URL for automatic host detection
// This works on both localhost and LAN (192.168.x.x)
const API_URL = window.location.origin;  // Automatically uses the current host
let currentChatId = null;
let chats = JSON.parse(localStorage.getItem('chats')) || {};
let currentMessages = [];
let mediaRecorder;
let audioChunks = [];
let isRecording = false;
let sessionId = generateSessionId();

// Generate unique session ID
function generateSessionId() {
    return 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
}

function addMessage(sender, content) {
    const chatArea = document.getElementById('chat-area');
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${sender}`;
    
    // Support markdown-style formatting for AI responses
    if (sender === 'ai') {
        messageDiv.innerHTML = formatMessage(content);
    } else {
        messageDiv.textContent = content;
    }
    
    chatArea.appendChild(messageDiv);
    chatArea.scrollTop = chatArea.scrollHeight;
    currentMessages.push({ sender, content });
}

// CHANGED: Enhanced formatMessage to detect and handle conversation logs by trying to parse as JSON
function formatMessage(text) {
    // If text looks like a conversation log (contains Python-style class names), try formatting it
    try {
        if (typeof text === 'string' && /(?:HumanMessage|AIMessage|ToolMessage)/.test(text)) {
            const extracted = formatConversationLog(text);
            // If formatting succeeded, return it
            if (extracted && !extracted.startsWith('Error') && extracted !== 'No final AI response found.') {
                return extracted;
            }
            // else fall through to plain formatting
        }
    } catch (e) {
        // fall back to normal formatting
    }
    
    // Simple formatting: convert newlines to <br> and preserve structure
    // For plain strings (not conversation dumps) also unescape common sequences
    const cleaned = cleanEscapes(typeof text === 'string' ? text : String(text));
    return markdownToHtml(escapeHtml(cleaned));
}

// Escape text to avoid XSS when using innerHTML for plain text
function escapeHtml(unsafe) {
    if (unsafe === null || unsafe === undefined) return '';
    return String(unsafe)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

/* ---------- New helpers for cleaning and formatting ---------- */

// Convert escaped sequences like "\n" into real newlines and handle unicode escapes
function cleanEscapes(s) {
    if (!s && s !== "") return "";
    let out = String(s);

    // Remove wrapping quotes if entire string is wrapped in quotes
    if ((out.startsWith('"') && out.endsWith('"')) || (out.startsWith("'") && out.endsWith("'"))) {
        // but only remove if matching pairs and not an inner quote-heavy text
        const inner = out.slice(1, -1);
        if (!inner.includes('\n') && !inner.includes('\\n')) {
            out = inner;
        }
    }

    // Common escape sequences used in Python reprs or JSON-in-string
    out = out.replace(/\\r/g, '\r')
             .replace(/\\n/g, '\n')
             .replace(/\\t/g, '\t')
             .replace(/\\f/g, '\f')
             .replace(/\\v/g, '\v')
             .replace(/\\\\/g, '\\')
             .replace(/\\u202f/g, ' ') // narrow no-break space
             .replace(/\\u00A0/g, ' ') // no-break space
             .replace(/\u202f/g, ' ')  // if actual char present
             .replace(/\u00A0/g, ' ');

    // Replace Python repr escapes like '\xa0' -> space (basic)
    out = out.replace(/\\x([0-9A-Fa-f]{2})/g, function(_, hex) {
        return String.fromCharCode(parseInt(hex, 16));
    });

    // Unescape unicode escape sequences \uXXXX
    out = out.replace(/\\u([0-9A-Fa-f]{4})/g, function(_, hex) {
        return String.fromCharCode(parseInt(hex, 16));
    });

    return out;
}

// Convert a markdown-like string to HTML (handles headings, bold/italic, lists, and pipe tables)
function markdownToHtml(s) {
    if (!s) return '';

    // First, split into lines to detect tables
    const lines = s.split('\n');

    // Detect pipe table block(s). We'll convert each contiguous block of lines that look like a table.
    let html = '';
    let i = 0;
    while (i < lines.length) {
        const line = lines[i];

        // Table detection: line contains '|' and next line contains at least '-' or ':' (separator)
        if (/\|/.test(line) && i + 1 < lines.length && /\|?[\s-:|]+\-+[\s-:|]*/.test(lines[i + 1])) {
            // collect table lines
            const tableLines = [];
            // header
            tableLines.push(line);
            i++;
            // separator line
            const sepLine = lines[i];
            i++;
            // collect following rows until a blank line or non-pipe line
            while (i < lines.length && /\|/.test(lines[i])) {
                tableLines.push(lines[i]);
                i++;
            }

            html += convertPipeTableToHtml(tableLines);
            html += '<br>'; // spacing after table
            continue;
        }

        // Non-table lines processed for headings, lists, bold/italic, and inline code
        // Headings
        const headingMatch = line.match(/^(#{1,6})\s*(.*)$/);
        if (headingMatch) {
            const level = headingMatch[1].length;
            html += `<h${level}>${applyInlineFormatting(escapeHtml(headingMatch[2].trim()))}</h${level}>`;
            html += '\n';
            i++;
            continue;
        }

        // Bullet list
        if (/^\s*[-*+]\s+/.test(line)) {
            // collect contiguous list items
            const items = [];
            while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
                items.push(lines[i].replace(/^\s*[-*+]\s+/, ''));
                i++;
            }
            html += '<ul>\n';
            items.forEach(it => {
                html += `<li>${applyInlineFormatting(escapeHtml(cleanEscapes(it.trim())))}</li>\n`;
            });
            html += '</ul>\n';
            continue;
        }

        // Numbered list
        if (/^\s*\d+\.\s+/.test(line)) {
            const items = [];
            while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
                items.push(lines[i].replace(/^\s*\d+\.\s+/, ''));
                i++;
            }
            html += '<ol>\n';
            items.forEach(it => {
                html += `<li>${applyInlineFormatting(escapeHtml(cleanEscapes(it.trim())))}</li>\n`;
            });
            html += '</ol>\n';
            continue;
        }

        // Blockquote lines start with '>'
        if (/^\s*>\s?/.test(line)) {
            const quotes = [];
            while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
                quotes.push(lines[i].replace(/^\s*>\s?/, ''));
                i++;
            }
            html += `<blockquote>${applyInlineFormatting(escapeHtml(cleanEscapes(quotes.join('\n'))))}</blockquote>\n`;
            continue;
        }

        // Horizontal rule
        if (/^---+$/.test(line.trim())) {
            html += '<hr>';
            i++;
            continue;
        }

        // Empty line -> paragraph break
        if (line.trim() === '') {
            html += '<br>';
            i++;
            continue;
        }

        // Regular paragraph line
        html += `<p>${applyInlineFormatting(escapeHtml(cleanEscapes(line)))}</p>\n`;
        i++;
    }

    return html;
}

// convert pipe-style markdown table lines to an HTML table
function convertPipeTableToHtml(tableLines) {
    if (!Array.isArray(tableLines) || tableLines.length === 0) return '';

    // Header is first line
    const headerLine = tableLines[0];
    const headerCells = splitTableRow(headerLine);

    // ignore the separator (second) line
    const bodyLines = tableLines.slice(2); // everything after header+sep

    let tbl = '<table class="md-table" style="border-collapse:collapse;">\n<thead>\n<tr>';
    headerCells.forEach(cell => {
        tbl += `<th style="border:1px solid #ccc;padding:6px;text-align:left">${applyInlineFormatting(escapeHtml(cleanEscapes(cell.trim())))}</th>`;
    });
    tbl += '</tr>\n</thead>\n<tbody>\n';

    bodyLines.forEach(rowLine => {
        const cells = splitTableRow(rowLine);
        tbl += '<tr>';
        for (let c = 0; c < headerCells.length; c++) {
            const cellText = cells[c] !== undefined ? cells[c] : '';
            tbl += `<td style="border:1px solid #eee;padding:6px;vertical-align:top">${applyInlineFormatting(escapeHtml(cleanEscapes(cellText.trim())))}</td>`;
        }
        tbl += '</tr>\n';
    });

    tbl += '</tbody>\n</table>\n';
    return tbl;
}

// splits a table row by top-level '|' ignoring leading/trailing empty pieces
function splitTableRow(row) {
    // Remove leading/trailing pipe if present
    let r = row.trim();
    if (r.startsWith('|')) r = r.slice(1);
    if (r.endsWith('|')) r = r.slice(0, -1);

    // Split by '|' and return array
    return r.split('|').map(cell => cell.replace(/\s+$/,'').replace(/^\s+/,''));
}

// Apply inline bold/italic/code replacements (after escaping)
function applyInlineFormatting(text) {
    if (!text) return '';
    // code spans `code`
    text = text.replace(/`([^`]+)`/g, '<code>$1</code>');
    // bold **
    text = text.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    // italic *
    text = text.replace(/\*(.*?)\*/g, '<em>$1</em>');
    // convert newlines into <br> for paragraphs inside cells
    text = text.replace(/\n/g, '<br>');
    return text;
}

/* ---------- End helpers ---------- */

// CHANGED: Modified to only output the content from the final AIMessage with actual response text
function formatConversationLog(conversationString) {
    try {
        // Attempt to extract the final AI content from the string (robust for Python-like reprs)
        const finalContentRaw = extractFinalAIFromString(conversationString);
        if (finalContentRaw) {
            // Unescape sequences (so '\n' becomes real newline)
            const finalClean = cleanEscapes(finalContentRaw);

            // Convert to safe HTML (markdown/tables -> HTML)
            return markdownToHtml(escapeHtml(finalClean));
        }

        // As a fallback, try to coerce the string into JSON by replacing single quotes with double quotes
        // and removing Python class names, then parse messages array.
        let fixed = conversationString
            .replace(/(\bHumanMessage\b|\bAIMessage\b|\bToolMessage\b)/g, '') // remove class names
            .replace(/None\b/g, 'null')
            .replace(/'/g, '"');

        // Remove Python-style named args like additional_kwargs=... by converting "key=value" -> "key": value
        // This is heuristic and should cover common cases
        fixed = fixed.replace(/([a-zA-Z0-9_]+)=/g, '"$1":');

        // Try to find "messages": [...]
        const msgIndex = fixed.indexOf('"messages"');
        if (msgIndex !== -1) {
            // try to parse substring starting at messages
            const sub = fixed.slice(fixed.indexOf('"messages"'));
            // wrap in object braces if necessary
            let candidate = sub;
            if (!candidate.trim().startsWith('"messages"')) candidate = `"messages": []`;
            try {
                const parsed = JSON.parse('{' + candidate + '}');
                if (parsed && Array.isArray(parsed.messages)) {
                    // find last message with content
                    for (let i = parsed.messages.length - 1; i >= 0; i--) {
                        const m = parsed.messages[i];
                        if (m && (m.content || m.message || m.text)) {
                            const content = m.content || m.message || m.text;
                            const cleaned = cleanEscapes(String(content));
                            return markdownToHtml(escapeHtml(cleaned));
                        }
                    }
                }
            } catch (e) {
                // parsing failed, fall through
            }
        }

        return 'No final AI response found.';
    } catch (error) {
        return `Error formatting conversation log: ${error.message}`;
    }
}

// Robust extractor for Python-style conversation string (Option A)
function extractFinalAIFromString(s) {
    if (!s || typeof s !== 'string') return null;

    // 1) Look for AIMessage(...) with content= '...' or content="..."
    // Use a global regex to collect all matches and pick the last one
    const aiRegex = /AIMessage\(\s*[^)]*?content\s*=\s*(['"`])([\s\S]*?)\1[\s\S]*?\)/g;
    let match;
    const aiMatches = [];
    while ((match = aiRegex.exec(s)) !== null) {
        // match[2] is the captured content
        aiMatches.push(match[2]);
    }
    if (aiMatches.length > 0) {
        return aiMatches[aiMatches.length - 1].trim();
    }

    // 2) Sometimes content appears as content: '...' or 'content': '...' inside dict-like entries
    const altRegex = /(?:AIMessage|)'?content'?\s*[:=]\s*(['"`])([\s\S]*?)\1/g;
    const altMatches = [];
    while ((match = altRegex.exec(s)) !== null) {
        altMatches.push(match[2]);
    }
    if (altMatches.length > 0) {
        return altMatches[altMatches.length - 1].trim();
    }

    // 3) As another fallback: try to locate the messages array and then find the last content= within it
    const messagesArrayRegex = /messages\s*:\s*\[([\s\S]*?)\]\s*,?/;
    const arrMatch = messagesArrayRegex.exec(s);
    if (arrMatch && arrMatch[1]) {
        const inside = arrMatch[1];
        // find all content= '...' inside
        const anyContentRegex = /content\s*[:=]\s*(['"`])([\s\S]*?)\1/g;
        const anyMatches = [];
        while ((match = anyContentRegex.exec(inside)) !== null) {
            anyMatches.push(match[2]);
        }
        if (anyMatches.length > 0) {
            return anyMatches[anyMatches.length - 1].trim();
        }
    }

    // 4) Last resort: try to find the last big quoted block (often the final AI output is a long quoted string)
    const longQuoteRegex = /(['"`])([\s\S]{50,}?)\1/g; // blocks >=50 chars
    const longMatches = [];
    while ((match = longQuoteRegex.exec(s)) !== null) {
        longMatches.push(match[2]);
    }
    if (longMatches.length > 0) {
        return longMatches[longMatches.length - 1].trim();
    }

    return null;
}

// Unified extractor that accepts either string (Option A) or parsed object (Option B)
function extractFinalAIMessageFromResponse(response) {
    try {
        // If response is a string (Option A)
        if (typeof response === 'string') {
            // try to extract final AI content from the Python-like string
            const extracted = extractFinalAIFromString(response);
            if (extracted) return extracted;
            // if nothing, return the raw string trimmed
            return response.trim();
        }

        // If response is an object with messages array (Option B)
        if (response && Array.isArray(response.messages)) {
            for (let i = response.messages.length - 1; i >= 0; i--) {
                const msg = response.messages[i];
                if (!msg) continue;
                // Possible shapes: { type: 'ai', content: '...' } or { role: 'assistant', content: '...' }
                const isAI =
                    msg.type === 'ai' ||
                    msg.role === 'assistant' ||
                    (msg.__class__ && /AIMessage/i.test(msg.__class__)) ||
                    (String(msg.id || '').startsWith('lc_run-') && (msg.content || msg.text));
                const content = msg.content || msg.text || msg.message;
                if (isAI && content && String(content).trim() !== '') {
                    return String(content).trim();
                }
            }
        }

        // If response.choices exists (OpenAI-like)
        if (response && Array.isArray(response.choices)) {
            for (let i = response.choices.length - 1; i >= 0; i--) {
                const ch = response.choices[i];
                if (ch && ch.message && ch.message.content) {
                    return ch.message.content;
                }
                if (ch && ch.text) return ch.text;
            }
        }

        // Fallback: if response has a direct response field that's a string
        if (response && typeof response.response === 'string') {
            return response.response.trim();
        }

        // Nothing found
        return null;
    } catch (err) {
        console.error('extractFinalAIMessageFromResponse error:', err);
        return null;
    }
}

async function sendMessage() {
    const promptInput = document.getElementById('prompt');
    const prompt = promptInput.value;
    
    if (prompt.trim()) {
        addMessage('user', prompt);
        promptInput.value = '';
        
        // Show loading indicator
        const loadingId = addLoadingMessage();
        
        try {
            const response = await fetch(`${API_URL}/api/chat`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    message: prompt,
                    session_id: sessionId
                })
            });
            
            const data = await response.json();
            
            // Remove loading indicator
            removeLoadingMessage(loadingId);
            
            if (data.success) {
                // data.response is Option A: a string containing Python-like conversation log
                // Use robust extractor to get only the final AI message content
                const raw = data.response || data;
                // raw may be an object or a string; extractor handles both
                const extracted = extractFinalAIMessageFromResponse(raw);
                // Clean escapes (so '\n' becomes a newline)
                const cleaned = cleanEscapes(extracted || '');
                // Convert to HTML (tables, headings, bold/italic, lists)
                const finalHtml = markdownToHtml(escapeHtml(cleaned));
                if (finalHtml) {
                    // Pass the final HTML into addMessage by sending a specially marked string
                    // Since addMessage calls formatMessage for ai sender, we can send the raw cleaned text
                    // so formatMessage will re-run the logic — to avoid double conversion, call addMessage with cleaned text
                    addMessage('ai', cleaned);
                } else {
                    addMessage('ai', 'No final AI message found.');
                }
                saveCurrentChat();
            } else {
                addMessage('ai', 'Error: ' + (data.error || 'Unknown error occurred'));
            }
        } catch (error) {
            removeLoadingMessage(loadingId);
            addMessage('ai', 'Error: Unable to connect to server. Please ensure Flask app is running.');
            console.error('Error:', error);
        }
    }
}

function addLoadingMessage() {
    const chatArea = document.getElementById('chat-area');
    const loadingDiv = document.createElement('div');
    loadingDiv.className = 'message ai loading';
    loadingDiv.id = 'loading-message';
    loadingDiv.innerHTML = '<span class="loading-dots">Thinking<span>.</span><span>.</span><span>.</span></span>';
    chatArea.appendChild(loadingDiv);
    chatArea.scrollTop = chatArea.scrollHeight;
    return 'loading-message';
}

function removeLoadingMessage(id) {
    const loadingMsg = document.getElementById(id);
    if (loadingMsg) {
        loadingMsg.remove();
    }
}

function handleKeyPress(event) {
    if (event.key === 'Enter') sendMessage();
}

async function startRecording() {
    if (isRecording) {
        // Stop recording
        mediaRecorder.stop();
        return;
    }
    
    // Check if we're on a secure context
    if (!window.isSecureContext) {
        const isLocalhost = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';
        if (!isLocalhost) {
            alert('Microphone access requires HTTPS when accessing from network.\n\n' +
                  'Please:\n' +
                  '1. Stop the Flask server (Ctrl+C)\n' +
                  '2. Run: ./generate_cert.sh\n' +
                  '3. Restart: python app.py\n' +
                  '4. Access via https:// instead of http://\n' +
                  '5. Accept the security warning in your browser');
            return;
        }
    }
    
    // Check if getUserMedia is available
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        alert('Microphone access is not available.\n\n' +
              'This might be because:\n' +
              '- You\'re using HTTP on a network connection (use HTTPS)\n' +
              '- Your browser doesn\'t support audio recording\n' +
              '- Microphone permissions are blocked');
        return;
    }
    
    try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaRecorder = new MediaRecorder(stream);
        audioChunks = [];
        isRecording = true;
        updateAudioButton(true);

        mediaRecorder.ondataavailable = event => {
            if (event.data.size > 0) {
                audioChunks.push(event.data);
            }
        };
        
        mediaRecorder.onstop = async () => {
            isRecording = false;
            updateAudioButton(false);
            
            // Stop all tracks to release microphone
            stream.getTracks().forEach(track => track.stop());
            
            // Create audio blob
            const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
            
            // Show loading message
            const loadingId = addLoadingMessage();
            
            try {
                // Send to Flask endpoint for transcription
                const formData = new FormData();
                formData.append('audio', audioBlob, 'recording.webm');
                formData.append('language', 'en-IN'); // Can be changed to 'hi-IN' for Hindi
                
                const response = await fetch(`${API_URL}/api/transcribe`, {
                    method: 'POST',
                    body: formData
                });
                
                const data = await response.json();
                
                removeLoadingMessage(loadingId);
                
                if (data.success) {
                    // Put transcribed text in input
                    const transcribedText = data.text;
                    document.getElementById('prompt').value = transcribedText;
                    
                    // Send the message
                    addMessage('user', `🎤 ${transcribedText}`);
                    document.getElementById('prompt').value = '';
                    
                    // Show loading indicator for AI response
                    const aiLoadingId = addLoadingMessage();
                    
                    try {
                        const chatResponse = await fetch(`${API_URL}/api/chat`, {
                            method: 'POST',
                            headers: {
                                'Content-Type': 'application/json'
                            },
                            body: JSON.stringify({
                                message: transcribedText,
                                session_id: sessionId
                            })
                        });
                        
                        const chatData = await chatResponse.json();
                        removeLoadingMessage(aiLoadingId);
                        
                        if (chatData.success) {
                            const raw = chatData.response || chatData;
                            const extracted = extractFinalAIMessageFromResponse(raw);
                            const cleaned = cleanEscapes(extracted || '');
                            const finalHtml = markdownToHtml(escapeHtml(cleaned));
                            if (cleaned) {
                                addMessage('ai', cleaned);
                            } else {
                                addMessage('ai', 'No final AI message found.');
                            }
                            saveCurrentChat();
                        } else {
                            addMessage('ai', 'Error: ' + (chatData.error || 'Unknown error occurred'));
                        }
                    } catch (error) {
                        removeLoadingMessage(aiLoadingId);
                        addMessage('ai', 'Error: Unable to send message. ' + error.message);
                    }
                } else {
                    addMessage('ai', 'Error: ' + (data.error || 'Could not transcribe audio'));
                }
            } catch (error) {
                removeLoadingMessage(loadingId);
                addMessage('ai', 'Error: Unable to transcribe audio. ' + error.message);
                console.error('Transcription error:', error);
            }
        };
        
        // Start recording
        mediaRecorder.start();
        
        // Auto-stop after 10 seconds (can be adjusted)
        setTimeout(() => {
            if (isRecording) {
                mediaRecorder.stop();
            }
        }, 10000);
        
    } catch (err) {
        const errorMsg = err.name === 'NotAllowedError' 
            ? 'Microphone permission denied. Please allow microphone access in your browser settings.'
            : err.name === 'NotFoundError'
            ? 'No microphone found. Please connect a microphone and try again.'
            : err.name === 'NotReadableError'
            ? 'Microphone is already in use by another application.'
            : 'Microphone error: ' + err.message;
        
        alert(errorMsg);
        isRecording = false;
        updateAudioButton(false);
        console.error('Microphone error:', err);
    }
}

function updateAudioButton(recording) {
    const btn = document.getElementById('audio-btn');
    if (recording) {
        btn.textContent = '🔴'; // Red dot for recording
        btn.classList.add('recording');
    } else {
        btn.textContent = '🎤'; // Microphone icon
        btn.classList.remove('recording');
    }
}

function newChat() {
    currentChatId = Date.now().toString();
    currentMessages = [];
    document.getElementById('chat-area').innerHTML = '';
    updateHistory();
}

function loadChat(chatId) {
    currentChatId = chatId;
    currentMessages = chats[chatId] || [];
    document.getElementById('chat-area').innerHTML = '';
    currentMessages.forEach(msg => addMessage(msg.sender, msg.content));
}

function saveCurrentChat() {
    if (currentChatId) {
        chats[currentChatId] = currentMessages;
        localStorage.setItem('chats', JSON.stringify(chats));
        updateHistory();
    }
}

function updateHistory() {
    const historyList = document.getElementById('chat-history');
    historyList.innerHTML = '';
    Object.keys(chats).forEach(id => {
        const li = document.createElement('li');
        li.textContent = `Chat ${id}`;
        li.onclick = () => loadChat(id);
        historyList.appendChild(li);
    });
}

// Initialize
newChat();
updateHistory();
