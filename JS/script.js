const ws = new WebSocket('ws://localhost:8765');
let currentChatId = null;
let chats = JSON.parse(localStorage.getItem('chats')) || {};
let currentMessages = [];
let mediaRecorder;
let audioChunks = [];
let isRecording = false;

ws.onmessage = function(event) {
    const data = JSON.parse(event.data);
    if (data.type === 'response') {
        addMessage('ai', data.content);
        saveCurrentChat();
    } else if (data.type === 'transcription') {
        // Add transcribed text as a user message in the chat
        addMessage('user', data.content);
        // Autoplay the audio
        document.getElementById('audio-preview').play();
        // Then send to AI for response
        ws.send(JSON.stringify({ type: 'text', content: data.content }));
    } else if (data.type === 'error') {
        addMessage('ai', 'Error: ' + data.content);
    }
};

function addMessage(sender, content) {
    const chatArea = document.getElementById('chat-area');
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${sender}`;
    messageDiv.textContent = content;
    chatArea.appendChild(messageDiv);
    chatArea.scrollTop = chatArea.scrollHeight;
    currentMessages.push({ sender, content });
}

function sendMessage() {
    const prompt = document.getElementById('prompt').value;
    if (prompt.trim()) {
        addMessage('user', prompt);
        ws.send(JSON.stringify({ type: 'text', content: prompt }));
        document.getElementById('prompt').value = '';
        saveCurrentChat();
    }
}

function handleKeyPress(event) {
    if (event.key === 'Enter') sendMessage();
}

async function startRecording() {
    if (isRecording) return; // Prevent multiple recordings
    try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaRecorder = new MediaRecorder(stream);
        audioChunks = [];
        isRecording = true;
        updateAudioButton(true); // Change icon to recording state

        mediaRecorder.ondataavailable = event => audioChunks.push(event.data);
        mediaRecorder.onstop = async () => {
            isRecording = false;
            updateAudioButton(false); // Revert icon
            const audioBlob = new Blob(audioChunks, { type: 'audio/wav' });
            const audioUrl = URL.createObjectURL(audioBlob);
            document.getElementById('audio-preview').src = audioUrl;
            // Send audio to backend for transcription
            const reader = new FileReader();
            reader.onload = () => {
                const base64Audio = reader.result.split(',')[1];
                ws.send(JSON.stringify({ type: 'audio', content: base64Audio }));
            };
            reader.readAsDataURL(audioBlob);
        };
        mediaRecorder.start();
        setTimeout(() => mediaRecorder.stop(), 5000); // Record for 5 seconds
    } catch (err) {
        alert('Microphone permission denied or error: ' + err.message);
        isRecording = false;
        updateAudioButton(false);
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