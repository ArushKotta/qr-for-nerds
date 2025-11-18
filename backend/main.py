"""
QR for Nerds - main.py

Author: Arush Kotta
Starting Date: October 21st, 2025
Date of Most Recent Update: November 18th, 2025

Description: This is the backend of the 'QR for Nerds' mini project.
             This FastAPI does two main things right now:
                 1. GET "/" --> Basic health/identiy check.
                                Returns a simple JSON payload so we know the server is up.
                 2. POST "/decode" --> Accepts an uploaded image (PNG/JPG/etc.) and tries to
                                       decode any QR code in it.
                 3. POST "/decode-url" --> Fetches an image fom a given URL and decodes QR.


                                       Under the hood:
                                       - Reads the uploaded bytes into an OpenCV image.
                                       - Attempts to decode with both:
                                           a) zxing-cpp for rich metadata like error correction
                                              level, raw bytes, symbolgy ID, orientation, etc.
                                           b) OpenCV's built-in QRCodeDetector for geometry and
                                              fallback decoding.
                                       - Merges results from both engines into a unified response
                                         shape.


                                       Features we return (so far, if available):
                                       - Decoded text (URL / Wifi configuration / vCard / plain text)
                                       - Classification of QR content type
                                       - Parsed Wifi fields
                                       - Parsed vCard fields
                                       - Corner coordinates of QR in the original image
                                       - Estimated QR version and module size (inferred from the warped QR crop)
                                       - Error correction level
                                       - Base64-encoded PNG of the original image with:
                                           > QR bounding box
                                           > Numbered corner dots
                                       - Base64-encoded PNG zoomed into the QR itself
                                       - Regenerated SVG version of the QR

                This code is structured so the frontend can call /decode, get back one JSON block,
                and immediately render:
                    - the decoded info
                    - the annotated overlay
                    - and all the extra nerdy stats
                
                
                NEW IN V0.1.1:
                - Added "\decode-url" endpoint for server-side fetching.
                - Added server-side image fetching via httpx.
                - Added generation of regenerated PNG dta to the JSON response.

"""


#============================== LIBRARY IMPORTS ======================================

#The standard library imports:
import base64 #This encodes bytes as a string to return in JSON
import io #This builds an in-memory bytes buffer
import os #This reads env vars to force a decoder for testing
import sys #This prints which Python runs this process (debug)


#The third-party imports:
import cv2
import numpy as np #This handles images as arrays
from fastapi import FastAPI #This imports the FastAPI library
from fastapi import File, UploadFile #This handles uploaded files
from fastapi.responses import JSONResponse #This handles JSON responses
from fastapi.middleware.cors import CORSMiddleware
import httpx #This performs HTTP requests on the server side (for URL-based images)
from pydantic import BaseModel, HttpUrl #This validates incoming JSON bodies (like URL payloads)
import segno #This constructs fresh QR codes

#Debug flag and helper:
DEBUG_MODE = os.getenv("QR_DEBUG", "false").lower() == "true"

def dprint(*args, **kwargs): #Debug Printer
    if DEBUG_MODE:
        print(*args, **kwargs)

#The conditional imports:
#================================= STARTUP DEBUG =====================================
dprint("DEBUG PYTHON EXE: ", sys.executable)

#This tries to import zxing-cpp; if not present, we fall back to OpenCV without breaking
try:
    import zxingcpp as zxing
    dprint("DEBUG ZXING IMPORTED: ", True)
    dprint("DEBUG ZXING VERSION: ", getattr(zxing, "__version__", "unknown"))
except Exception as e:
    zxing = None
    dprint("DEBUG ZXING IMPORT FAILED: ", e)

engine_used = os.getenv("QR_ENGINE")
dprint("DEBUG QR_ENGINE ENV: ", engine_used)

#================================ DEBUG SECTION END ==================================


#================================= FASTAPI SETUP =====================================

app = FastAPI() #This creates a FastAPI web app object

FRONTEND_ORIGINS = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
frontend_origin_env = os.getenv("FRONTEND_ORIGIN")
if frontend_origin_env:
    FRONTEND_ORIGINS.append(frontend_origin_env)

app.add_middleware(
    CORSMiddleware,
    allow_origins = FRONTEND_ORIGINS,
    allow_credentials = True,
    allow_methods = ["*"],
    allow_headers = ["*"],
)

@app.get("/") #This says, "when user visits /, run this function"
def home():
    return {"message": "Hello, QR for Nerds!"} #The JSON response



#============================ SHARED RESULT SCHEMA HELPER =================================

#This creates a standard result shape regardless of which decoder runs
def _mk_decode_result(
    text = None,
    points = None,
    ecc = None,
    encoding = None,
    raw_bytes = None,
    fmt = None,
    orientation = None,
    symbology_identifier = None,
    valid = None,
    error = None,
    metadata = None,
    regenerated_svg_b64 = None,
    opencv_straight_size = None,
    engine = None,
    qr_version = None,
    module_count = None
):
    return {
        "text": text,
        "points": points,
        "ecc_level": ecc,
        "encoding_guess": encoding,
        "raw_bytes": raw_bytes,
        "format": fmt,
        "orientation": orientation,
        "symbology_identifier": symbology_identifier,
        "valid": valid,
        "error": error,
        "metadata": metadata or {},
        "regenerated_svg_b64": regenerated_svg_b64,
        "opencv_straight_size": opencv_straight_size,
        "qr_version": qr_version,
        "module_count": module_count,
        "_engine": engine
    }



#============================ CORE UTILITY FUNCTIONS =================================

#This function reads raw bytes into an OpenCV image and checks for integrity
def decode_image(contents: bytes):
    nparr = np.frombuffer(contents, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    #The check:
    if img is None or img.size == 0:
        return None

    if len(img.shape) == 3: #This ensures that the image is in an 8-bit BGR format
        img = cv2.convertScaleAbs(img)

    return img


#This function generates a clean png of the QR code
def generate_png_b64(text, ecc_level = None):
    try:
        if not text:
            return None
        
        error_level = None
        if ecc_level and str(ecc_level).upper() in ['L', 'M', 'Q', 'H']:
            error_level = str(ecc_level).upper()
    
        #Making the QR
        qr = segno.make(text, error = error_level)
    
        buff = io.BytesIO()
        qr.save(buff, kind = "png", scale = 10, border = 4)
        buff.seek(0)
    
        return base64.b64encode(buff.read()).decode('utf-8')
    
    except Exception as e:
        dprint("DEBUG generate_png_64 EXCEPTION: ", e)
        return None
    
    


#This function infers QR version/module size from a warped QR image size
def infer_version_from_openCV_warp_size(warp_size_tuple):
    try:
        if(warp_size_tuple is None or warp_size_tuple[0] is None or warp_size_tuple[1] is None):
            return None, None #(version_guess, module_count_guess)

        #Using the smaller dimension
        pix_w, pix_h = warp_size_tuple
        pix_dim = min(pix_w, pix_h)

        #All possible moudle counts for QR versions (1 to 40)
        possible_modules = [21 + (4 * (v - 1)) for v in range(1, 41)]

        best_v = None
        best_mod = None
        best_err = None

        for v_idx, mod_count in enumerate(possible_modules, start = 1):
            scale = pix_dim / float(mod_count) #Pixels per module
            frac_off = abs(scale - round(scale)) #Distance to an integer size
            err = frac_off

            #Choosing the best fit
            if best_err is None or frac_off < best_err:
                best_err = frac_off
                best_v = v_idx
                best_mod = mod_count

        if best_v is None or best_mod is None:
            return None, None

        return best_v, best_mod

    except Exception as e:
        dprint("DEBUG infer_version_from_openCV_warp_size EXCEPTION: ", e)
        return None, None
        


#This function attempts to decode using zxing-cpp and returns rich metadata if available
def _decode_with_zxing(img):
    if zxing is None:
        dprint("DEBUG ZXING: module not available, skipping") #Debug
        return _mk_decode_result(engine = "zxing")

    try: #Converting BGR to RGB for zxing-cpp
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        rgb = np.ascontiguousarray(rgb, dtype = np.uint8) #Making sure that memory is contiguous
    except Exception as e:
        dprint("DEBUG ZXING COLOR CONVERT EXCEPTION: ", e) #Debug
        return _mk_decode_result(engine = "zxing")
    
    try: #Forcing to read qr-codes only
        results = zxing.read_barcodes(rgb, formats = zxing.BarcodeFormat.QRCode) #Decoding a single QR code
    except Exception as e:
        dprint("DEBUG ZXING EXCEPTION: ", e) #Debug
        return _mk_decode_result(engine = "zxing")

    dprint("DEBUG ZXING RESULTS COUNT: ", len(results) if results is not None else "None") #Debug
    
    if not results:
        dprint("DEBUG ZXING: no barcodes found (falling back to openCV)") #Debug
        return _mk_decode_result(engine = "zxing")

    result = results[0]
    dprint("DEBUG ZXING RESULT:", result) #Debug


#====== Extracting Primary Fields ======

    #Trying to extract all values:
    
    #Text
    text_val = None
    try:
        text_val = getattr(result, "text", None)
        dprint("DEBUG ZXING RESULT text: ", text_val) #Debug
    except Exception as e:
        print("DEBUG ZXING text EXCEPTION: ", e)

    #Corner points / Position
    pts = None
    try:
        pos = getattr(result, "position", None)
        if pos is not None and all(hasattr(pos, name) for name in ("top_left", "top_right", "bottom_right", "bottom_left")):
            pts = np.array([
                [pos.top_left.x, pos.top_left.y],
                [pos.top_right.x, pos.top_right.y],
                [pos.bottom_right.x, pos.bottom_right.y],
                [pos.bottom_left.x, pos.bottom_left.y]
            ], dtype=np.float32)
        else:
            dprint("DEBUG ZXING POINTS: unexpected 'position' shape/type: ", type(pos)) #Debug
    except Exception as e:
        dprint("DEBUG ZXING points EXCEPTION: ", e)

    #Raw bytes
    raw_bytes = None
    try:
        rb = getattr(result, "bytes", None)
        if rb is not None:
            raw_bytes = bytes(rb)
    except Exception as e:
        dprint("DEBUG ZXING RAW BYTES EXCEPTION: ", e) #Debug

    #Error Correction
    ecc = None
    try:
        ecc = getattr(result, "ec_level", None) #Usually "L","M","Q","H"
    except Exception as e:
        dprint("DEBUG ZXING ecc EXCEPTION: ", e)

    #QR Type
    enc_guess = None
    try:
        content_type_obj = getattr(result, "content_type", None)

        if content_type_obj is not None:
            enc_guess = str(content_type_obj)
    except Exception as e:
        dprint("DEBUG ZXING enc_guess EXCEPTION: ", e)

    #Format
    fmt_val = None
    try:
        fmt_val = getattr(result, "format", None) #Like "QR_CODE"
    except Exception as e:
        dprint("DEBUG ZXING fmt_val EXCEPTION: ", e)

    #QR orientation
    orient_val = None
    try:
        orient_val = getattr(result, "orientation", None) #0,90,180,270
    except Exception as e:
        dprint("DEBUG ZXING orient_val EXCEPTION: ", e)

    #Symbology identifier
    symb_id_val = None
    try:
        symb_id_val = getattr(result, "symbology_identifier", None) #Like "]Q3"
    except Exception as e:
        dprint("DEBUG ZXING symb_id_val EXCEPTION: ", e)

    #Validity
    valid_flag = None
    try:
        valid_flag = getattr(result, "valid", None) #True/False decode success flag
    except Exception as e:
        dprint("DEBUG ZXING valid_flag EXCEPTION: ", e)

    #Error message
    err_msg = None
    try:
        err_msg = getattr(result, "error", None) #If decoder reported an error
    except Exception as e:
        dprint("DEBUG ZXING err_msg EXCEPTION: ", e)


    meta_map = {}
    try:
        md = getattr(result, "metadata", None)
        if md is not None:
            if hasattr(md, "items"):
                meta_map = dict(md.items())
            elif isinstance(md, dict):
                meta_map = dict(md)

        if isinstance(md, dict):
            if ecc is None and isinstance(getattr(result, "metadata", None), dict):
                ecc = result.metadata.get("ErrorCorrectionLevel", ecc)

            if enc_guess is None and isinstance(getattr(result, "metadata", None), dict):
                enc_guess = result.metadata.get("ContentType", enc_guess)

    except Exception as e:
        dprint("DEBUG ZXING metadata EXCEPTION: ", e)

    #Reconstructing the QR code into an SVG
    regenerated_svg_b64 = None
    try:
        if hasattr(result, "to_svg"):
            svg_string = result.to_svg()
            if svg_string:
                regenerated_svg_b64 = base64.b64encode(svg_string.encode("utf-8")).decode("ascii")
    except Exception as e:
        dprint("DEBUG ZXING to_svg EXCEPTION: ", e)


    #Final debug line
    dprint("DEBUG ZXING EXTRACTED -->",
          "ECC:", ecc,
          "EncodingGuess:", enc_guess,
          "Format:", fmt_val,
          "Orientation:", orient_val,
          "SymID:", symb_id_val,
          "Valid:", valid_flag)

    return _mk_decode_result(
        text = text_val,
        points = pts,
        ecc = ecc,
        encoding = enc_guess,
        raw_bytes = raw_bytes,
        fmt = fmt_val,
        orientation = orient_val,
        symbology_identifier = symb_id_val,
        valid = valid_flag,
        error = err_msg,
        metadata = meta_map,
        regenerated_svg_b64 = regenerated_svg_b64,
        opencv_straight_size = None,
        engine = "zxing",
        qr_version = None,
        module_count = None
    ) 


#This function uses OpenCV as a fallback path and as a geometry source
def _decode_with_opencv(img):
    detector = cv2.QRCodeDetector() #Creating a QR detector object

    try:
        text, points, straight = detector.detectAndDecode(img) #Detecting and decoding QR
    except Exception as e:
        dprint("DEBUG OPENCV exception: ", e) #Debug
        return _mk_decode_result()

    if not text:
        dprint("DEBUG OPENCV: no text decoded") #Debug
        return _mk_decode_result()

    pts = None
    if points is not None:
        try: #Normalizing points to a (4, 2) array when available
            pts = points.reshape(-1, 2).astype(np.float32)
        except Exception as e:
            dprint("DEBUG OPENCV POINTS reshape error: ", e) #Debug
            pts = None

    straight_size = None
    try:
        if straight is not None and straight.size > 0:
            h, w = straight.shape[:2]
            straight_size = (w, h)
    except Exception as e:
        dprint("DEBUG OPENCV straight size EXCEPTION: ", e) #Debug

    return _mk_decode_result(
        text = text,
        points = pts,
        ecc = None,
        encoding = None,
        raw_bytes = None,
        fmt = "QR_CODE", #QRCodeDetector specifically targets QR
        orientation = None,
        symbology_identifier = None,
        valid = None,
        error = None,
        metadata = {},
        regenerated_svg_b64 = None,
        opencv_straight_size=straight_size,
        engine = "opencv",
        qr_version = None,
        module_count = None
    )


#This function first tries zxing-cpp for rich metadata, then goes to OpenCV's geometry info.
def decode_qr_core(img):

    #Using both engines
    zres = _decode_with_zxing(img) 
    ores = _decode_with_opencv(img)

    final = _mk_decode_result() #Staring with a blank standard shape, that will hold vlaues returned by both engines

    z_points = zres.get("points")
    o_points = ores.get("points")
    
    final["text"] = zres.get("text") or ores.get("text")

    if z_points is not None:
        final["points"] = z_points #Storing points from zxing first, if possible
    else:
        final["points"] = o_points #Storing from openCV, if not possible.
    
    
    #Storing zxing's metadata
    for k in [
        "ecc_level",
        "encoding_guess",
        "raw_bytes",
        "format",
        "orientation",
        "symbology_identifier",
        "valid",
        "error",
        "metadata",
        "regenerated_svg_b64"
    ]:
        if zres.get(k) is not None:
            final[k] = zres[k]

    #Trying to attach openCV's data
    if ores.get("opencv_straight_size"):
        final["opencv_straight_size"] = ores["opencv_straight_size"]
        v_guess, mod_guess = infer_version_from_openCV_warp_size(ores["opencv_straight_size"])
        final["qr_version"] = v_guess
        final["module_count"] = mod_guess

    #Checking which engine worked
    z_ok = bool(zres.get("text"))
    o_ok = bool(ores.get("text"))


    if z_ok and o_ok:
        final["_engine"] = "both"
    elif z_ok and not o_ok:
        final["_engine"] = "zxing"
    elif o_ok and not z_ok:
        final["_engine"] = "opencv"
    else: final["_engine"] = "none"

    return final


#============================= PARSERS & CLASSIFIERS =================================

#This function parses wifi payload string into a dict
def parse_wifi_payload(data: str):
    try:
        parts = data[5:].split(";")
        wifi_info = {}
        for part in parts:
            if ":" in part:
                key, value = part.split(":", 1)
                key_map = {"S": "SSID", "T": "Encryption Type", "P": "Password", "H": "Hidden"}
                wifi_info[key_map.get(key, key)] = value.strip()

        return {k: v for k, v in wifi_info.items() if v != ""}

    except Exception as e:
        dprint("DEBUG parse_wifi_payload EXCEPTION: ", e)
        return {"error": "failed to parse Wifi info"}


#This function parses vCard payload string into a dict
def parse_vcard_payload(data: str):
    try:
        lines = data.splitlines()
        vcard_info = {}
        for line in lines:
            if line.startswith("FN:"):
                vcard_info["Full Name"] = line[3:].strip()
            elif line.startswith("TEL:"):
                vcard_info["Phone"] = line[4:].strip()
            elif line.startswith("EMAIL:"):
                vcard_info["Email"] = line[6:].strip()
            elif line.startswith("ORG:"):
                vcard_info["Organization"] = line[4:].strip()
            elif line.startswith("TITLE:"):
                vcard_info["Title"] = line[6:].strip()

        return vcard_info if vcard_info else {"note": "no standard vCard fields found"}

    except Exception as e:
        dprint("DEBUG parse_vcard_payload EXCEPTION: ", e)
        return {"error": "failed to parse vCard info"}


def classify_from_text(data: str):
    qr_type = "Not Found"
    wifi_info = None
    vcard_info = None

    if not data:
        return qr_type, wifi_info, vcard_info


    if data.startswith("http://") or data.startswith("https://"):
        qr_type = "URL"
    elif data.startswith("WIFI:"):
        qr_type = "Wi-Fi"
        wifi_info = parse_wifi_payload(data)
    elif data.startswith("BEGIN:VCARD"):
        qr_type = "vCard"
        vcard_info = parse_vcard_payload(data)
    else:
        qr_type = "Text"

    return qr_type, wifi_info, vcard_info



#================================ VISUALIZATION ====================================

def annotate_image_both(img, points):
    annotated = img.copy()

    h, w = annotated.shape[:2]
    diag = ((w * w) + (h * h)) ** 0.5 #Image diagonal

    base_thickness = max(1, int(diag/600)) #The line thickness
    outline_thickness = max(1, int(base_thickness * 2)) #Thicker outline underlines
    circle_radius = max(3, int(diag/150)) #Radius of the corner dot
    font_scale = max(0.5, diag/2000) #Scale of the font for putText
    font_thickness = max(1, int(font_scale * 2))

    #Colors in BGR:
    main_box_color = (0, 200, 0)
    outline_color = (0, 0, 0)
    corner_color = (0, 0, 255)
    text_color = (255, 255, 255)
    
    pts = None
    if points is not None:
        try:
            pts = np.array(points).astype(np.int32).reshape(-1, 2)
        except Exception as e:
            print(f"Error: Failed to prepare QR points for drawing. Skipping annotation. Error: {e}")
            pts = None

    if pts is not None and len(pts) >= 4:
        img_h, img_w = h, w

        if np.any(pts < 0) or np.any(pts[:, 0] >= img_w) or np.any(pts[:, 1] >= img_h):
            print(f"Warning: Detected QR points are out of image bounds. Skipping annotation. Invalid points: {pts}")

        else:
            cv2.polylines(annotated, [pts], isClosed = True, color = outline_color, thickness = outline_thickness)
            cv2.polylines(annotated, [pts], isClosed = True, color = main_box_color, thickness = base_thickness, lineType = cv2.LINE_AA)

            for i, (x, y) in enumerate(pts):
                cv2.circle(annotated, (x, y), radius = circle_radius + max(1, int(circle_radius * 0.3)), color = outline_color, thickness = -1)
                cv2.circle(annotated, (x, y), radius = circle_radius, color = corner_color, thickness = -1)

                txt = f"{i + 1}"
                (txt_size, baseline) = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, font_scale, font_thickness)
                tw, th = txt_size 
                tx, ty = int(x + int((circle_radius * 1.2) + 2)), int(y - int(circle_radius * 0.6))
                if (tx + tw) > img_w:
                    tx = x - tw - int(circle_radius * 1.2) - 2
                if (ty - th) < 0:
                    ty = y + th + int(circle_radius * 0.6)
                        
                cv2.putText(annotated, txt, (tx + 1, ty + 1), cv2.FONT_HERSHEY_SIMPLEX, font_scale, outline_color, font_thickness, cv2.LINE_AA)
                cv2.putText(annotated, txt, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, font_scale, text_color, font_thickness, cv2.LINE_AA)

    try:
        success, png = cv2.imencode('.png', annotated)
        if not success:
            print("ERROR: cv2.imencode returned False")
            return annotated, None

        annotated_b64 = base64.b64encode(png.tobytes()).decode('ascii')

    except Exception as e:
        print(f"ERROR: annotate_image failed during encoding: {e}")
        annotated_b64 = None

    return annotated, annotated_b64


#This function crops and zooms into the location of the QR code from the original image
def crop_qr_region(img, points):
    try:
        if img is None or points is None:
            return None

        pts = np.array(points).reshape(-1, 2)

        xs = pts[:, 0]
        ys = pts[:, 1]

        min_x = int(xs.min())
        max_x = int(xs.max())

        min_y = int(ys.min())
        max_y = int(ys.max())


        pad = 100
        h, w = img.shape[:2]
        pad_x1 = max(min_x - pad, 0)
        pad_y1 = max(min_y - pad, 0)
        pad_x2 = min(max_x + pad, img.shape[1] - 1)
        pad_y2 = min(max_y + pad, img.shape[0] - 1)

        if pad_x2 <= pad_x1 or pad_y2 <= pad_y1:
            return None

        crop = img[pad_y1:pad_y2, pad_x1:pad_x2].copy()

        success, png = cv2.imencode(".png", crop)
        if not success:
            return None

        return base64.b64encode(png.tobytes()).decode('ascii')

    except Exception as e:
        dprint("DEBUG crop_qr_region EXCEPTION: ", e)
        return None



#============================== URL DECODE REQUEST MODEL =============================

#This defines the JSON body structure for URL-based decode requests
class DecodeUrlRequest(BaseModel):
    url: HttpUrl


#========================= CORE DECODE PIPELINE (FROM BYTES) =========================

#This function takes raw image bytes and runs the full decode pipeline, returning a JSONResponse
def decode_qr_from_bytes(contents: bytes):
    dprint("DEBUG: read uploaded bytes, len = ", len(contents))
    
    img = decode_image(contents) #Decoding the image

    if img is None:
        print(f"ERROR: decode_image returned None - invalid image or unsupported format.")
        return JSONResponse({"error": "Invalid or corrupted image file"}, status_code = 400)

    core = decode_qr_core(img) #Decoding the unified adapter

    if not core["text"]:
        return JSONResponse({
            "data": None,
            "points": None,
            "type": "Not Found",
            "wifi_info": None,
            "vcard_info": None,
            "annotated_image_base64": None,
            "qr_crop_base64": None,
            "error_correction_level": None,
            "version": None,
            "size_modules": None,
            "size_label": None,
            "encoding_guess": None
        }) #The JSON response when not found

    qr_type, wifi_info, vcard_info = classify_from_text(core["text"]) #Classifying from text only QR codes
    
    regenerated_png_b64 = generate_png_b64(core["text"], core.get("ecc_level")) #Genetrating the png


    qr_version = core.get("qr_version")
    size_modules = core.get("module_count")
    size_label = f"{size_modules} x {size_modules}" if size_modules else None
    annotated_img_bgr, annotated_b64 = annotate_image_both(img, core["points"])
    qr_crop_b64 = crop_qr_region(annotated_img_bgr, core["points"])
    
    
    #============ Debug Section Start ===================
    dprint("========== DEBUG START ==========")
    dprint("IMG SHAPE (original upload): ", img.shape)

    dprint("CORE DUMP: ")
    for k,v in core.items():
        if k == "points":
            dprint("   points: ", v)
            if v is not None:
                try:
                    dprint("   points.shape: ", v.shape)
                    dprint("   points dtype: ", v.dtype)
                    dprint("   points min/max x: ", np.min(v[:,0]), np.max(v[:,0]))
                    dprint("   points min/max y: ", np.min(v[:,1]), np.max(v[:,1]))
                except Exception as e:
                    dprint("   points stats failed: ", e)
        else:
            dprint(f"{k}: ", v)

    dprint("QR TYPE: ", qr_type)
    dprint("ANNOTATED_B64 HEAD: ", (annotated_b64 or "")[:20])
    dprint("QR_CROP_B64 HEAD: ", (qr_crop_b64 or "")[:20])
    dprint("========== DEBUG END ==========")
    #============ Debug Section End ===================


    return JSONResponse({
        "data": core["text"],
        "points": core["points"].tolist() if core["points"] is not None else None,
        "type": qr_type,
        "wifi_info": wifi_info if qr_type == "Wi-Fi" else None,
        "vcard_info": vcard_info if qr_type == "vCard" else None,
        "annotated_image_base64": annotated_b64,
        "qr_crop_base64": qr_crop_b64,
        "regenerated_png_base64": regenerated_png_b64,
        "error_correction_level": core["ecc_level"],
        "version": qr_version,
        "size_modules": size_modules,
        "size_label": size_label,
        "encoding_guess": core["encoding_guess"],
        "svg_b64": core.get("regenerated_svg_b64"),
        "debug_engine_used": core.get("_engine")
    }) #The JSON response when found



#=============================== FASTAPI ENDPOINT ====================================

#This endpoint will accept a file
@app.post("/decode")
async def decode_qr(file: UploadFile = File(...)):
    contents = await file.read() #Pauses the function until reading is complete
    dprint("DEBUG: read uploaded file, bytes = ", len(contents)) #Debug
    return decode_qr_from_bytes(contents)



#This endpoint will accept a URL instead of a file
@app.post("/decode-url")
async def decode_qr_from_url(body: DecodeUrlRequest):
    url = str(body.url)
    dprint("DEBUG /decode-url incoming URL: ", url) #Debug
    
    try:
        #Fetching the image server-side to avoid browser CORS limitations
        async with httpx.AsyncClient() as client:
            resp = await client.get(url)
    except Exception as e:
        dprint("DEBUG decode-url fetch exception: ", e) #Debug
        return JSONResponse({"error": "Failed to fetch image from URL"}, status_code = 400)
    
    if resp.status_code != 200:
        dprint("DEBUG decode-url bad status: ", resp.status_code)
        return JSONResponse({"error": f"Failed to fetch image from URL (status {resp.status_code})"}, status_code = 400)
    
    content_type = resp.headers.get("content-type", "")
    if not content_type.startswith("image/"):
        dprint("DEBUG decode-url non-image content-type: ", content_type)
        return JSONResponse({"error": "URL does not point to an image"}, status_code = 400)
        
    contents = resp.content
    return decode_qr_from_bytes(contents)
