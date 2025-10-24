// --- Backend URL ---
const BACKEND_URL = ''; // Relative path for Vercel deployment
// Use 'http://localhost:5000' for local testing

// --- Default Avatar Path (Served by Frontend/Vercel) ---
const DEFAULT_AVATAR_STATIC_PATH = "/avatars/default_avatar.png"; // Make sure this file exists in web/avatars

// --- Elements ---
const avatarPreview = document.getElementById('avatarPreview');
const avatarUpload = document.getElementById('avatarUpload');
const avatarWrapper = document.getElementById('avatarWrapper');
const displayNameInput = document.getElementById('displayName');
const statusMessageInput = document.getElementById('statusMessage');
const saveProfileBtn = document.getElementById('saveProfileBtn');
const cancelBtn = document.getElementById('cancelBtn');
const saveMessage = document.getElementById('saveMessage');

let username = localStorage.getItem('luvisa_user') || null;
let currentAvatarFile = null; // To hold the selected file object for upload
const MAX_AVATAR_SIZE_KB = 80; // For frontend check

// ---------- Initialization ----------
window.addEventListener('DOMContentLoaded', async () => {
    if (!username) { window.location.href = 'login.html'; return; }
    if (avatarWrapper) avatarWrapper.addEventListener('click', () => avatarUpload.click());
    if (avatarUpload) avatarUpload.addEventListener('change', handleAvatarChange);
    if (saveProfileBtn) saveProfileBtn.addEventListener('click', saveProfileChanges);
    if (cancelBtn) cancelBtn.addEventListener('click', () => window.location.href = 'index.html');
    await loadCurrentProfile();
});

// ---------- Load Current Profile ----------
async function loadCurrentProfile() {
    saveMessage.textContent = 'Loading profile...';
    try {
        const response = await fetch(`/api/profile?email=${encodeURIComponent(username)}`); // Relative URL
        const data = await response.json();

        if (response.ok && data.success && data.profile) {
            const profile = data.profile;
            displayNameInput.value = profile.display_name || username.split('@')[0];
            statusMessageInput.value = profile.status || 'Hey there! I’m using Luvisa 💗';

            // --- UPDATED: Handle Data URI or default ---
            if (profile.avatar && profile.avatar.startsWith('data:image')) { // Check if avatar is a non-null Data URI
                avatarPreview.src = profile.avatar; // Use the Data URI directly
            } else {
                avatarPreview.src = DEFAULT_AVATAR_STATIC_PATH; // Use static default path if avatar is null or invalid
            }
            // --- End Update ---

            saveMessage.textContent = '';
        } else {
             console.error('Failed load profile:', data.message);
             saveMessage.textContent = `Error: ${data.message || 'Could not load profile.'}`;
             saveMessage.className = 'save-message error';
             // Set defaults
             displayNameInput.value = username.split('@')[0];
             statusMessageInput.value = 'Hey there! I’m using Luvisa 💗';
             avatarPreview.src = DEFAULT_AVATAR_STATIC_PATH; // Use static default path
        }
    } catch (error) {
        console.error('Load profile network error:', error);
        saveMessage.textContent = 'Network error loading profile.';
        saveMessage.className = 'save-message error';
        // Set defaults
        displayNameInput.value = username.split('@')[0];
        statusMessageInput.value = 'Hey there! I’m using Luvisa 💗';
        avatarPreview.src = DEFAULT_AVATAR_STATIC_PATH; // Use static default path
    }
}

// ---------- Handle Avatar Selection ----------
function handleAvatarChange(event) {
    const file = event.target.files[0];
    saveMessage.textContent = ''; // Clear message
    saveMessage.className = 'save-message';

    if (file && file.type.startsWith("image/")) {
        // Frontend size check
        if (file.size > MAX_AVATAR_SIZE_KB * 1024) {
             saveMessage.textContent = `Image too large! Please choose one under ${MAX_AVATAR_SIZE_KB} KB.`;
             saveMessage.className = 'save-message error';
             avatarUpload.value = ''; // Clear the selection
             currentAvatarFile = null;
             return;
        }

        currentAvatarFile = file; // Store the valid file object
        const reader = new FileReader();
        reader.onload = (e) => {
            avatarPreview.src = e.target.result; // Show preview (this generates a Data URI for the preview)
        };
        reader.readAsDataURL(file);
    } else {
        currentAvatarFile = null;
        if (file) { // Error only if file selected was invalid
            saveMessage.textContent = 'Please select a valid image file.';
            saveMessage.className = 'save-message error';
        }
        // When selection is cancelled or invalid, keep the currently loaded avatar (from DB or default) displayed.
        // DO NOT reset avatarPreview.src here unless you want it to go blank or back to default immediately.
    }
}

// ---------- Save Profile Changes ----------
async function saveProfileChanges() {
    const displayName = displayNameInput.value.trim();
    const statusMessage = statusMessageInput.value.trim();

    if (!displayName) { /* ... keep validation ... */ return; }

    saveProfileBtn.classList.add("loading");
    saveProfileBtn.disabled = true;
    saveMessage.textContent = 'Saving...';
    saveMessage.className = 'save-message';

    const formData = new FormData();
    formData.append('email', username);
    formData.append('display_name', displayName);
    formData.append('status_message', statusMessage);
    if (currentAvatarFile) {
        formData.append('avatar_file', currentAvatarFile); // Send the file
    }

    try {
        const response = await fetch(`/api/profile`, { // Relative URL
            method: 'POST',
            body: formData
        });
        const data = await response.json();

        if (response.ok && data.success) {
            saveMessage.textContent = data.message;
            saveMessage.className = 'save-message success';

            // --- UPDATED: Update preview with Data URI from response ---
            // The backend now refetches the profile after saving and returns it
            if(data.profile && data.profile.avatar && data.profile.avatar.startsWith('data:image')) {
                 avatarPreview.src = data.profile.avatar; // Use the returned Data URI
            } else {
                 // If backend didn't return an avatar Data URI (e.g., kept old one not refetched, or error),
                 // set to default static path.
                 avatarPreview.src = DEFAULT_AVATAR_STATIC_PATH;
            }
            // --- End Update ---

            currentAvatarFile = null; // Reset file state
            avatarUpload.value = ''; // Clear the file input visually
            // Optionally redirect
             setTimeout(() => window.location.href = 'index.html', 1500);
        } else {
            // Handle specific errors like size limit
            if (response.status === 413) {
                 saveMessage.textContent = data.message || `Avatar image is too large (max ${MAX_AVATAR_SIZE_KB} KB).`;
            } else {
                 saveMessage.textContent = `Error: ${data.message || 'Failed to save profile.'}`;
            }
            saveMessage.className = 'save-message error';
        }
    } catch (error) { /* ... keep network error handling ... */
        console.error('Save profile network error:', error);
        saveMessage.textContent = 'Network error saving profile.';
        saveMessage.className = 'save-message error';
    } finally {
        saveProfileBtn.classList.remove("loading");
        saveProfileBtn.disabled = false;
    }
}