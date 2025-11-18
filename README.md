# **QR for Nerds v0.1.1**

**QR for Nerds** is a mini full-stack project I built to explore how much technical information I can extract from a QR code — not just the text inside it, but all the nerdy metadata behind the scenes. I wanted to decode a QR image, analyze it with multiple engines, annotate it visually, and present everything cleanly through a simple frontend. **This version (v0.1.1) adds support for URL decoding, structured Wi-Fi/vCard parsing, and regenerated PNG downloads.**

This repo includes both my backend (FastAPI + Python) and my frontend (React + Vite + Tailwind). Together, they create a small but powerful QR analysis tool.

---

## **Backend (FastAPI)**

The backend is where all the decoding happens. It was built it using:

- **FastAPI**
- **zxing-cpp**
- **OpenCV**
- **httpx**
- **segno**

The `/decode` endpoint returns:

- Decoded text
- QR type (URL, Wi-Fi, vCard, or text)
- Corner points
- Module count & version estimate
- ECC level
- Annotated QR image (base64)
- Zoomed QR crop (base64)
- Regenerated SVG
- Parsed Wi-Fi or vCard info

---

The **POST /decode-url** endpoint was added to allow server-side fetching of remote image URLs.

---

## **Frontend (React + Vite + Tailwind)**

The frontend lets you:

- Drag/drop or browse for a QR image  **or drop an image URL.**
- Decode it via the backend.
- View metadata, annotated overlay, and zoomed crop.
- **Displays structured Wi-Fi and vCard data cleanly.**
- **Download regenerated QR as SVG or high-quality PN.G**

---

## **Project Structure**

qr-for-nerds/
  backend/
  frontend/
  Sample QR Codes/
  README.md
  .gitignore

---

## **Backend — Running Locally**

cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload

---

## **Frontend — Running Locally**

cd frontend
npm install

Create .env:
VITE_API_URL = "http://127.0.0.1:8000"

npm run dev

---

## **API Reference**

POST /decode

Accepts: multipart/form-data (file field)

Returns:
- data
- type
- points
- error_correction_level
- version
- size_modules
- annotated_image_base64
- qr_crop_base64
- svg_b64
- wifi_info / vcard_info

Example:

curl -X POST -F "file=@yourqr.png" http://127.0.0.1:8000/decode

POST /decode-url

Accepts: application/json (body: {"url": "..."})
Returns: (Same as /decode)

Example:

curl -X POST -H "Content-Type: application/json" -d '{"url": "https://example.com/qr.png"}' http://127.0.0.1:8000/decode-url

---

## **Sample QR Codes**

There are a few sample QR codes I collected from here and there to test out the project. You may use them to quickly test the program if you wish. Located in /sample_QR_codes.

---

## **Sandbox**

This is a small folder with some early development artifacts:
- test_upload.html: The very first HTML file I wrote to quickly upload and test the backend and the JSON respose.
- image_decoder.py: I wrote this small python file to test the annotated image output that we get in base64. This takes in the JSON output file (if prompted to make), then parses the base64 image, and decodes it into a png.
Nothing critical lives here. This is just a scratch space from when I was building the project initally.
Located in /Sandbox.

---

## **About Me**

Arush Kotta
Comp Sci @ Wayne State University
2025
