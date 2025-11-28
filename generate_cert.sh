#!/bin/bash
# Generate self-signed SSL certificate for Flask app

echo "Generating self-signed SSL certificate..."

# Create certs directory if it doesn't exist
mkdir -p certs

# Generate private key and certificate
openssl req -x509 -newkey rsa:4096 -nodes \
    -out certs/cert.pem \
    -keyout certs/key.pem \
    -days 365 \
    -subj "/C=IN/ST=Rajasthan/L=Jaipur/O=Agriculture/CN=localhost"

echo ""
echo "✓ Certificate generated successfully!"
echo "✓ Files created:"
echo "  - certs/cert.pem (public certificate)"
echo "  - certs/key.pem (private key)"
echo ""
echo "⚠️  IMPORTANT: When accessing via HTTPS, your browser will show a security warning."
echo "   This is normal for self-signed certificates. Click 'Advanced' and 'Proceed'."
echo ""
