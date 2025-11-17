import json, base64

# Load the response file
with open("JSON FILE DESTINATION HERE.json", "r") as f: #Place your JSON file destination here, replacing, "JSON FILE DESTINATION HERE"
    data = json.load(f)

print("TOP LEVEL KEYS:", list(data.keys()))

# Get the base64 string of the annotated image
b64_image = data["qr_crop_base64"]

# Decode it back into a PNG
if b64_image:
    image_bytes = base64.b64decode(b64_image)
    with open("annotated.png", "wb") as img_file:
        img_file.write(image_bytes)
    print("Annotated image saved as annotated.png")
else:
    print("No image data found in response.")
