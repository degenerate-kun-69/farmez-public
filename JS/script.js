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

function formatMessage(text) {
    // Simple formatting: convert newlines to <br> and preserve structure
    return text
        .replace(/\n/g, '<br>')
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>');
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
                addMessage('ai', data.response);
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
                            addMessage('ai', chatData.response);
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
        alert('Microphone permission denied or not available: ' + err.message);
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