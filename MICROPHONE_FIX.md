# Quick Start Guide - Microphone Access Fix

## Problem Solved ✅
Microphone access was failing when accessing the app from local network (192.168.x.x) because browsers require HTTPS for microphone access (except on localhost).

## What Was Done

### 1. Created SSL Certificate Generator (`generate_cert.sh`)
- Generates self-signed SSL certificate
- Valid for 365 days
- Creates `certs/cert.pem` and `certs/key.pem`

### 2. Updated Flask App (`app.py`)
- Auto-detects SSL certificates
- Runs in HTTPS mode if certificates exist
- Falls back to HTTP if no certificates
- Shows local IP address and proper URLs

### 3. Enhanced JavaScript (`JS/script.js`)
- Checks if running in secure context
- Shows helpful error messages
- Guides users to enable HTTPS
- Better error handling for microphone permissions

## How to Use

### Step 1: Generate Certificate (First Time Only)
```bash
./generate_cert.sh
```

### Step 2: Start the App
```bash
python app.py
```

### Step 3: Access the App

**On the same computer:**
```
https://localhost:5000
```

**From phone/tablet on same network:**
```
https://192.168.x.x:5000
```
*(Use the IP shown in the terminal)*

### Step 4: Accept Certificate Warning
- Click "Advanced"
- Click "Proceed to localhost (unsafe)"
- This is safe - it's your own certificate

### Step 5: Allow Microphone
- Browser will ask for microphone permission
- Click "Allow"
- 🎤 Button will now work!

## Testing Checklist

- [ ] Run `./generate_cert.sh`
- [ ] Start app with `python app.py`
- [ ] See "Running in HTTPS mode" message
- [ ] Access via `https://localhost:5000`
- [ ] Accept certificate warning
- [ ] Click 🎤 button
- [ ] Allow microphone access
- [ ] Recording works!

## If Microphone Still Doesn't Work

1. **Check URL** - Must be `https://` not `http://`
2. **Reload page** - After accepting certificate
3. **Check permissions** - Look for 🎤 icon in address bar
4. **Try different browser** - Chrome, Firefox, Edge all work
5. **Check console** - Press F12, look for errors

## Mobile Device Setup (Android/iOS)

1. Connect phone to **same WiFi** as computer
2. Note the IP address shown when starting Flask app
3. On phone, open browser and go to `https://192.168.x.x:5000`
4. Accept certificate warning (differs by browser)
5. Allow microphone when prompted
6. Test 🎤 button

## Files Modified

- ✅ `app.py` - Added HTTPS support
- ✅ `JS/script.js` - Better error handling
- ✅ `generate_cert.sh` - New certificate generator
- ✅ `certs/` - New directory with SSL certificates
- ✅ `HTTPS_SETUP.md` - Detailed documentation

## Notes

- Certificate is valid for 365 days
- Regenerate with `./generate_cert.sh` if expired
- Safe for local network use
- Not for public internet (use Let's Encrypt for that)

---

**Your microphone should now work from any device on the network!** 🎤✅
