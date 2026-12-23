import os
import openslide
from PIL import Image

def get_wsi_magnification(wsi_path):
    if not os.path.exists(wsi_path):
        return "Error: File not found."
    
    try:
        # Open the massive slide without loading pixels into RAM
        slide = openslide.OpenSlide(wsi_path)
        
        # --- Method 1: Check standard OpenSlide objective power tag ---
        mag = slide.properties.get(openslide.PROPERTY_NAME_OBJECTIVE_POWER)
        if mag:
            return f"{int(float(mag))}x"
            
        # --- Method 2: Check vendor-specific metadata dictionary ---
        # Some scanners dump everything into custom fields
        for key, value in slide.properties.items():
            if 'magnification' in key.lower() or 'objective' in key.lower():
                # Extract numbers if it's nested in a text string
                digits = ''.join(filter(str.isdigit, str(value)))
                if digits in ['20', '40']:
                    return f"{digits}x"

        # --- Method 3: Calculate via Microns Per Pixel (MPP) ---
        # This is foolproof if the slide is calibrated.
        mpp_x = slide.properties.get(openslide.PROPERTY_NAME_MPP_X)
        if mpp_x:
            mpp_x = float(mpp_x)
            # Standard WSI boundaries for 40x and 20x objectives
            if 0.15 <= mpp_x <= 0.35:
                return "40x"
            elif 0.36 <= mpp_x <= 0.65:
                return "20x"

        return "Unknown (No WSI metadata found)"
        
    except Exception as e:
        return f"Error reading slide with OpenSlide: {str(e)}"

# ==========================================
# RUNNING THE CODE
# ==========================================
#if __name__ == "__main__":
import os
from PIL import Image

#def get_wsi_magnification(img):
#    # Your function logic goes here
#    pass

if __name__ == "__main__":
    IMAGE_FILE = "/N/project/prostate_cancer_ai/Histopathology_Dataset/LEOPARD/Cancerous_LEOPARD_Patches/Cancerous_patches/"
    
    # os.walk yields: current folder path, subdirectories, and filenames
    for root, dirs, files in os.walk(IMAGE_FILE):
        for file in files:
            # Check for image files to avoid processing hidden system files
            if file.lower().endswith(('.png', '.jpg', '.jpeg', '.tif', '.tiff')):
                # Combine folder path and filename
                full_path = os.path.join(root, file)
                
                try:
                    with Image.open(full_path) as img:
                        print(f"File: {file}")
                        print(f"Size: {img.size}")
                        print(f"Format: {img.format}")
                        print(f"INFO: {img.info}") 
                    # Call your function INSIDE the block while the image is open
                    #result = get_wsi_magnification(img)
                     #print(f"WSI Magnification: {result}\n")
                        
                except Exception as e:
                    print(f"Could not process {file}: {e}")
#the main code makes sense when there is metadata of the image you're passing in rest of the cases omit the loops and uncomment the last 2 lines and directly pass the image file(single).

#result = get_wsi_magnification(img)
#print(f"WSI Magnification: {result}")
