// --- Backend URL ---
const BACKEND_URL = ''; // Relative path for Vercel deployment
// Use 'http://localhost:5000' for local testing

// --- Default Avatar Path (Served by Frontend/Vercel) ---
const DEFAULT_AVATAR_STATIC_PATH = "/avatars/default_avatar.png"; // Make sure this file exists in web/avatars

// --- Elements ---
const luvisaProfilePic = document.getElementById('luvisaProfilePic');
const luvisaProfileModal = document.getElementById('luvisaProfileModal');
const closeLuvisaProfileBtn = document.getElementById('closeLuvisaProfileBtn');
const chatbox = document.getElementById('chatbox');
const userInput = document.getElementById('userInput');
const sendBtn = document.getElementById('sendBtn');
const userAvatarHeader = document.getElementById('userAvatarHeader');
const dropdown = document.getElementById('profileDropdown');
const dropdownAvatar = document.getElementById('dropdownAvatar');
const dropdownName = document.getElementById('dropdownName');
const dropdownStatus = document.getElementById('dropdownStatus');
const headerUserName = document.getElementById('headerUserName');
const notifySound = document.getElementById('notifySound');

let username = localStorage.getItem('luvisa_user') || null;

// --- Background Setting (Unchanged) ---
document.addEventListener("DOMContentLoaded", () => {
    setRandomBackground();
});
function setRandomBackground() { /* ... code unchanged ... */
    const backgrounds = [ "backgrounds/bg1.jpg", /* ... */ "backgrounds/bg5.jpg" ];
    const randomBg = backgrounds[Math.floor(Math.random() * backgrounds.length)];
    chatbox.style.backgroundImage = `url('${randomBg}')`;
}


// ---------- Initialization ----------
window.addEventListener('DOMContentLoaded', async () => {
    if (!username) { window.location.href = 'login.html'; return; }

    sendBtn.addEventListener('click', sendMessage);
    userInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') sendMessage(); });

    // User Dropdown Logic
    userAvatarHeader.addEventListener('click', (ev) => { ev.stopPropagation(); toggleDropdown(true); });
    document.addEventListener('click', (ev) => { if (!dropdown.contains(ev.target) && ev.target !== userAvatarHeader) toggleDropdown(false); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') toggleDropdown(false); });

    // Dropdown buttons
    document.getElementById('editProfileBtn').addEventListener('click', () => { toggleDropdown(false); window.location.href = 'profile.html'; });
    document.getElementById('forgetBtn').addEventListener('click', async () => { /* ... code unchanged ... */
        toggleDropdown(false);
        if (!confirm('Forget conversation?')) return;
        try {
            const response = await fetch(`/api/forget_memory`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: username }) });
            const data = await response.json();
            alert(data.message); if (response.ok && data.success) chatbox.innerHTML = '';
        } catch (e) { console.error('Forget err:', e); alert('Could not forget.'); }
    });
    document.getElementById('logoutBtn').addEventListener('click', () => { /* ... code unchanged ... */
        toggleDropdown(false); if (!confirm('Logout?')) return;
        localStorage.removeItem('luvisa_user'); window.location.href = 'login.html';
    });

    // Luvisa Profile Modal Logic
    luvisaProfilePic.addEventListener('click', () => toggleLuvisaProfile(true));
    closeLuvisaProfileBtn.addEventListener('click', () => toggleLuvisaProfile(false));
    luvisaProfileModal.addEventListener('click', (event) => { if (event.target === luvisaProfileModal) toggleLuvisaProfile(false); });

    // Initial Load
    await loadAndApplyProfile(username);
    await loadChatHistory(username);
    setTimeout(() => userInput.focus(), 200);
});

function toggleDropdown(show) { /* ... code unchanged ... */
    dropdown.classList.toggle('show', show);
    dropdown.setAttribute('aria-hidden', !show);
}

function toggleLuvisaProfile(show) { /* ... code unchanged ... */
    luvisaProfileModal.classList.toggle('show', show);
}

// ---------- Profile / header ----------
async function loadAndApplyProfile(user) {
    try {
        const response = await fetch(`/api/profile?email=${encodeURIComponent(user)}`); // Relative URL
        const data = await response.json();

        if (response.ok && data.success && data.profile) {
            const profile = data.profile;
            const displayName = profile.display_name || user.split('@')[0];

            // --- UPDATED: Handle Data URI or default ---
            // Check if profile.avatar exists and starts with 'data:image'
            if (profile.avatar && profile.avatar.startsWith('data:image')) {
                dropdownAvatar.src = profile.avatar; // Use Data URI
                userAvatarHeader.src = profile.avatar; // Use Data URI
            } else {
                dropdownAvatar.src = DEFAULT_AVATAR_STATIC_PATH; // Use static default path
                userAvatarHeader.src = DEFAULT_AVATAR_STATIC_PATH; // Use static default path
            }
            // --- End Update ---

            headerUserName.textContent = displayName;
            dropdownName.textContent = displayName;
            dropdownStatus.textContent = profile.status || 'Online';
        } else {
             console.error('Failed load profile:', data.message);
             // Set defaults
             headerUserName.textContent = user.split('@')[0];
             dropdownName.textContent = user.split('@')[0];
             dropdownStatus.textContent = 'Online';
             dropdownAvatar.src = DEFAULT_AVATAR_STATIC_PATH;
             userAvatarHeader.src = DEFAULT_AVATAR_STATIC_PATH;
        }
    } catch (err) {
        console.error('Load profile network error:', err);
        // Set defaults on network error
         headerUserName.textContent = user.split('@')[0];
         dropdownName.textContent = user.split('@')[0];
         dropdownStatus.textContent = 'Offline?';
         dropdownAvatar.src = DEFAULT_AVATAR_STATIC_PATH;
         userAvatarHeader.src = DEFAULT_AVATAR_STATIC_PATH;
    }
}

// ---------- Chat history ----------
async function loadChatHistory(user) {
    try {
        const response = await fetch(`/api/chat_history?email=${encodeURIComponent(user)}`); // Relative URL
        const data = await response.json();

        if (response.ok && data.success) {
            chatbox.innerHTML = '';
            data.history.forEach(m => appendMessage(m.sender === 'user' ? 'user' : 'luvisa', m.message, m.time));
            chatbox.scrollTop = chatbox.scrollHeight;
        } else {
            console.error('Failed load history:', data.message); appendMessage('luvisa', "Couldn't load messages 😥");
        }
    } catch (err) {
        console.error('Load history network error:', err); appendMessage('luvisa', "Error loading history 💔");
    }
}

// ---------- Append message helper (Unchanged) ----------
function appendMessage(type, text, atTime = null) { /* ... code unchanged ... */
    const wrapper = document.createElement('div'); wrapper.className = `message ${type}-message`;
    const bubble = document.createElement('div'); bubble.className = 'message-bubble';
    const msg = document.createElement('div'); msg.className = 'message-text'; msg.textContent = text;
    const timeDiv = document.createElement('div'); timeDiv.className = 'message-time'; timeDiv.textContent = formatTime(atTime);
    bubble.appendChild(msg); bubble.appendChild(timeDiv); wrapper.appendChild(bubble); chatbox.appendChild(wrapper);
    chatbox.scrollTop = chatbox.scrollHeight; return wrapper;
}

// ---------- Format Time helper (Unchanged) ----------
function formatTime(atTime) { /* ... code unchanged ... */
    if (!atTime) return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    try { if (/\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}/.test(atTime)) { const dt = new Date(atTime.replace(' ', 'T') + 'Z'); return dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }); } } catch (e) {} return atTime;
}

// ---------- Typing indicator (Unchanged) ----------
function showTypingBubble() { /* ... code unchanged ... */
    const wrap = document.createElement('div'); wrap.className = 'message luvisa-message typing-message';
    const bubble = document.createElement('div'); bubble.className = 'message-bubble'; bubble.innerHTML = `<div class="typing-dots"><span></span><span></span><span></span></div>`;
    wrap.appendChild(bubble); chatbox.appendChild(wrap); chatbox.scrollTop = chatbox.scrollHeight; return wrap;
}

// ---------- Send flow ----------
async function sendMessage() {
    const text = userInput.value.trim();
    if (!text || !username) return;

    userInput.value = '';
    appendMessage('user', text);
    const typing = showTypingBubble();

    try {
        const response = await fetch(`/api/chat`, { // Relative URL
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email: username, text: text })
        });
        const data = await response.json();

        if (typing?.parentNode) typing.parentNode.removeChild(typing); // Safely remove typing

        if (response.ok && data.success) {
            appendMessage('luvisa', data.reply);
            if (notifySound) notifySound.play().catch(e => console.warn("Audio err:", e));
        } else {
            console.error('Reply err:', data.message); appendMessage('luvisa', data.message || "Sorry... 💔");
        }
    } catch (err) {
        if (typing?.parentNode) typing.parentNode.removeChild(typing); // Safely remove typing
        appendMessage('luvisa', "Sorry, connection trouble 😥");
        console.error('Send network error:', err);
    }
}