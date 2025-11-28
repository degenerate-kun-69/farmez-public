# HTTPS Setup for Microphone Access over LAN

## Problem
Modern browsers (Chrome, Firefox, etc.) **block microphone access on non-HTTPS connections** except for `localhost`. This means the audio recording feature won't work when accessing the app from:
- `http://192.168.x.x:5000` (your local network IP)
- Any non-localhost HTTP connection

## Solution: Enable HTTPS

### Step 1: Generate SSL Certificate

Run the certificate generation script:

```bash
./generate_cert.sh
```

This creates:
- `certs/cert.pem` - SSL certificate
- `certs/key.pem` - Private key

The certificate is valid for **365 days**.

### Step 2: Start the Flask App

```bash
python app.py
```

The app will automatically detect the SSL certificates and run in HTTPS mode.

### Step 3: Access the Application

**From the same computer:**
```
https://localhost:5000
```

**From other devices on the same network:**
```
https://192.168.x.x:5000
```
*(Replace `192.168.x.x` with your actual IP address shown in the terminal)*

### Step 4: Accept the Security Warning

Since we're using a **self-signed certificate**, your browser will show a security warning:

1. Click **"Advanced"** or **"Show Details"**
2. Click **"Proceed to localhost (unsafe)"** or **"Accept the Risk and Continue"**
3. The app will load normally

**This is safe** - it's your own certificate on your own network.

## Browser-Specific Instructions

### Chrome/Edge
1. You'll see "Your connection is not private"
2. Click "Advanced"
3. Click "Proceed to localhost (unsafe)"

### Firefox
1. You'll see "Warning: Potential Security Risk Ahead"
2. Click "Advanced"
3. Click "Accept the Risk and Continue"

### Safari (iOS/macOS)
1. Tap "Show Details"
2. Tap "visit this website"
3. Tap "Visit Website" again to confirm

### Mobile Devices
For Android/iOS devices to access your app:
1. Make sure your phone is on the **same WiFi network**
2. Access `https://192.168.x.x:5000` (use your computer's IP)
3. Accept the certificate warning as described above
4. Grant microphone permission when prompted

## Troubleshooting

### Microphone still not working?

**Check 1: Using HTTPS?**
- URL must start with `https://` (not `http://`)
- Look for the padlock icon in the address bar

**Check 2: Certificate accepted?**
- Reload the page after accepting the certificate
- Check browser console (F12) for errors

**Check 3: Microphone permissions**
- Browser might be blocking microphone access
- Check site settings in your browser
- Look for a camera/microphone icon in the address bar

**Check 4: Firewall**
```bash
# Allow Flask through firewall (if needed)
sudo ufw allow 5000/tcp
```

### Certificate expired?

Regenerate the certificate:
```bash
./generate_cert.sh
```

### Want to use a different port?

Edit `app.py` and change `port=5000` to your desired port (e.g., `port=8443`)

## Technical Details

### Why HTTPS is Required

The WebRTC APIs (including `getUserMedia` for microphone access) are **restricted to secure contexts** by the W3C specification for security reasons:

- **HTTP** ❌ - Blocked (except localhost)
- **HTTPS** ✅ - Allowed
- **localhost** ✅ - Allowed (special exception)

### Self-Signed vs. Real Certificate

**Self-Signed (what we're using):**
- ✅ Free
- ✅ Works for local network
- ❌ Browser warning
- ❌ Not for production/public internet

**Real Certificate (Let's Encrypt, etc.):**
- ✅ No browser warnings
- ✅ Works anywhere
- ❌ Requires a domain name
- ❌ More complex setup

For a local agricultural advisory system, **self-signed is perfect**.

## Alternative: Localhost-Only Access

If you only want to access from the same computer and don't need HTTPS:

1. Remove the `certs/` folder
2. Access via `http://localhost:5000`
3. Microphone will work on localhost without HTTPS

## Production Deployment

For production deployment on the internet, consider:
1. **Let's Encrypt** - Free SSL certificates
2. **Reverse proxy** (Nginx/Apache) with SSL
3. **Cloud platforms** (AWS, Heroku, etc.) with built-in SSL

---

**Note:** This setup is designed for local network use (farm/field deployment). The self-signed certificate warning is expected and safe to accept on your own network.
