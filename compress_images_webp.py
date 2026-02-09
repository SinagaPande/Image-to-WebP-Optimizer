import os
import shutil
import sys
from PIL import Image, ImageCms
from PIL.ExifTags import TAGS, GPSTAGS

# --- DUKUNGAN HEIC/HEIF --- Wajib terinstall
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIF_SUPPORT = True
except ImportError:
    HEIF_SUPPORT = False
    print("❌ ERROR: Pillow-HEIF tidak terinstall!")
    print("Instal dengan: pip install pillow-heif")
    sys.exit(1)

# --- KONFIGURASI ---
INPUT_FOLDER = ""  # Akan diisi oleh pengguna
OUTPUT_FOLDER_SUFFIX = '_Optimized'
MAX_WIDTH = 1920  # Resolusi maksimal (Full HD)
QUALITY = 75      # Kualitas WebP (0-100), 75 adalah sweet spot

# --- FUNGSI UTILITAS BARU ---
def get_exif_orientation(image):
    """Mengambil nilai orientasi EXIF dari gambar."""
    try:
        exif = image.getexif()
        if exif:
            # Tag 274 adalah Orientation dalam EXIF
            return exif.get(274)
    except Exception:
        pass
    return None

def apply_exif_orientation(image):
    """Mengaplikasikan rotasi berdasarkan metadata EXIF Orientation."""
    orientation = get_exif_orientation(image)
    
    if orientation is None:
        return image, False
    
    rotated = False
    original_mode = image.mode
    
    # Konversi ke mode yang mendukung rotasi lengkap
    if image.mode not in ['RGB', 'RGBA']:
        if 'A' in image.mode or image.mode == 'P':
            image = image.convert('RGBA')
        else:
            image = image.convert('RGB')
    
    # Aplikasikan transformasi sesuai spesifikasi EXIF Orientation
    if orientation == 2:
        # Mirror horizontal
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        rotated = True
    elif orientation == 3:
        # Rotate 180°
        image = image.transpose(Image.Transpose.ROTATE_180)
        rotated = True
    elif orientation == 4:
        # Mirror vertical
        image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        rotated = True
    elif orientation == 5:
        # Mirror horizontal + Rotate 90° CW
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        image = image.transpose(Image.Transpose.ROTATE_90)
        rotated = True
    elif orientation == 6:
        # Rotate 90° CW
        image = image.transpose(Image.Transpose.ROTATE_270)
        rotated = True
    elif orientation == 7:
        # Mirror horizontal + Rotate 90° CCW
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        image = image.transpose(Image.Transpose.ROTATE_270)
        rotated = True
    elif orientation == 8:
        # Rotate 90° CCW
        image = image.transpose(Image.Transpose.ROTATE_90)
        rotated = True
    
    # Kembalikan ke mode asli jika diperlukan
    if original_mode != image.mode and original_mode not in ['RGB', 'RGBA']:
        if original_mode == 'P' or 'A' in original_mode:
            image = image.convert('RGBA')
        else:
            image = image.convert('RGB')
    
    return image, rotated

def convert_to_srgb(image):
    """Konversi color profile ke sRGB untuk konsistensi browser."""
    try:
        # Dapatkan ICC profile dari gambar
        icc = image.info.get('icc_profile')
        
        if icc:
            # Buka ICC profile dari bytes
            src_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            
            # Buat profile sRGB
            srgb_profile = ImageCms.createProfile('sRGB')
            
            # Konversi dari source profile ke sRGB
            image = ImageCms.profileToProfile(
                image, 
                src_profile, 
                srgb_profile, 
                outputMode=image.mode
            )
            return image, True
    except Exception as e:
        # Jika gagal konversi, log dan lanjutkan dengan gambar asli
        print(f"⚠️  Konversi color profile gagal: {e}")
    
    return image, False

def optimize_images(input_folder_path):
    # Validasi input folder
    if not input_folder_path or not os.path.exists(input_folder_path):
        print(f"❌ Folder '{input_folder_path}' tidak ditemukan!")
        return
    
    # Set INPUT_FOLDER berdasarkan parameter
    INPUT_FOLDER = input_folder_path
    
    # Tentukan nama folder output (sama seperti input dengan suffix _Optimized)
    input_folder_name = os.path.basename(os.path.normpath(INPUT_FOLDER))
    OUTPUT_FOLDER = os.path.join(
        os.path.dirname(INPUT_FOLDER),
        input_folder_name + OUTPUT_FOLDER_SUFFIX
    )

    print(f"🚀 Memulai optimasi dari '{INPUT_FOLDER}' ke '{OUTPUT_FOLDER}'...\n")
    print("✅ Dukungan HEIC/HEIF: AKTIF (semua file HEIC/HEIF akan dikonversi ke WebP)")
    print("✅ Fitur tambahan: Normalisasi orientasi EXIF & konversi ke sRGB\n")

    for root, dirs, files in os.walk(INPUT_FOLDER):
        # Membuat struktur folder yang sama di folder output
        relative_path = os.path.relpath(root, INPUT_FOLDER)
        target_dir = os.path.join(OUTPUT_FOLDER, relative_path)
        
        if not os.path.exists(target_dir):
            os.makedirs(target_dir)

        for file in files:
            source_file = os.path.join(root, file)
            file_name, file_ext = os.path.splitext(file)
            
            # Cek tipe file - termasuk .heic dan .heif untuk konversi wajib
            if file_ext.lower() in ['.webp', '.jpg', '.jpeg', '.png', '.jfif', '.jpe', '.heic', '.heif']:
                # Tentukan nama file output (ubah ekstensi jadi .webp)
                target_file = os.path.join(target_dir, file_name + ".webp")
                
                # Skip jika file output sudah ada (prevent overwrite)
                if os.path.exists(target_file):
                    print(f"⚠️  Skipped: {file} (already exists)")
                    continue
                
                try:
                    with Image.open(source_file) as img:
                        original_size = os.path.getsize(source_file)
                        
                        # --- NORMALISASI ORIENTASI (POIN 1) ---
                        img, orientation_corrected = apply_exif_orientation(img)
                        if orientation_corrected:
                            print(f"↻  Orientation corrected: {file}")
                        
                        # --- NORMALISASI COLOR PROFILE (POIN 2a) ---
                        img, color_profile_converted = convert_to_srgb(img)
                        if color_profile_converted:
                            print(f"🎨 Color profile converted to sRGB: {file}")
                        
                        # Konversi ke mode RGBA/RGB untuk konsistensi
                        if img.mode in ('P', 'RGBA', 'LA'):
                            img = img.convert('RGBA')
                        else:
                            img = img.convert('RGB')
                        
                        # 1. RESIZE (Jika lebar > MAX_WIDTH) - jaga aspect ratio
                        if img.width > MAX_WIDTH:
                            ratio = MAX_WIDTH / img.width
                            new_height = int(img.height * ratio)
                            img = img.resize((MAX_WIDTH, new_height), Image.Resampling.LANCZOS)
                        
                        # 2. SAVE AS WEBP dengan pengaturan optimal
                        save_kwargs = {
                            'format': 'webp',
                            'quality': QUALITY,
                            'method': 6,  # metode kompresi untuk kualitas terbaik
                        }
                        
                        # Tambahkan parameter lossless untuk gambar dengan transparansi
                        if img.mode == 'RGBA':
                            save_kwargs['lossless'] = False  # False untuk size optimal dengan alpha
                        
                        # --- KEBIJAKAN METADATA (POIN 2c) ---
                        # Hapus semua metadata (EXIF, GPS, dll) untuk privasi dan konsistensi
                        save_kwargs['exif'] = b''  # Kosongkan metadata EXIF
                        
                        img.save(target_file, **save_kwargs)
                        
                        # Hitung kompresi
                        compressed_size = os.path.getsize(target_file)
                        compression_ratio = (1 - compressed_size / original_size) * 100
                        
                        format_info = ""
                        if file_ext.lower() in ['.heic', '.heif']:
                            format_info = " [HEIC→WebP]"
                        elif file_ext.lower() == '.webp':
                            format_info = " [WebP→WebP]"
                        else:
                            format_info = " [→WebP]"
                        
                        # --- LOGGING TEKNIS (POIN 2d) ---
                        log_details = []
                        if orientation_corrected:
                            log_details.append("orientation fixed")
                        if color_profile_converted:
                            log_details.append("sRGB converted")
                        if img.width <= MAX_WIDTH:
                            log_details.append("no resize needed")
                        
                        detail_str = f" ({', '.join(log_details)})" if log_details else ""
                        
                        print(f"✅ Converted: {file}{format_info} ({compression_ratio:.1f}% smaller){detail_str}")
                        
                except Exception as e:
                    print(f"❌ Error konversi pada {file}: {e}")
                    # Jangan salin file asli - gagal total untuk file ini
                    print(f"⚠️  File {file} TIDAK dikonversi dan TIDAK disalin (gagal konversi)")
            
            # Jika file SVG atau file non-raster lainnya, copy saja langsung
            elif file_ext.lower() in ['.svg', '.gif', '.bmp', '.tiff', '.tif']:
                target_file = os.path.join(target_dir, file)
                # Skip jika file sudah ada
                if os.path.exists(target_file):
                    print(f"⚠️  Skipped: {file} (already exists)")
                    continue
                shutil.copy2(source_file, target_file)
                print(f"ℹ️  Copied: {file}")
            
            # Skip file yang tidak dikenali
            else:
                print(f"⏭️  Skipped unknown format: {file}")

    print(f"\n🎉 Selesai! Cek folder '{OUTPUT_FOLDER}'.")
    print(f"📊 Summary:")
    print(f"  • Semua gambar raster dikonversi ke WebP")
    print(f"  • Orientasi EXIF dinormalisasi ke piksel fisik")
    print(f"  • Color profile dinormalisasi ke sRGB")
    print(f"  • Metadata dihapus untuk privasi dan konsistensi")

if __name__ == "__main__":
    print("Script Optimasi Gambar untuk Web Portfolio")
    print("=" * 50)
    print("✅ Dukungan HEIC/HEIF: Wajib terinstall")
    print("✅ Normalisasi orientasi EXIF (portrait/landscape tetap)")
    print("✅ Konversi color profile ke sRGB")
    print("=" * 50)
    
    # Import io untuk BytesIO
    import io
    
    # Meminta input folder dari pengguna
    input_folder = input("Masukkan path folder input: ").strip()
    
    # Hapus tanda kutip jika ada
    if (input_folder.startswith('"') and input_folder.endswith('"')) or \
       (input_folder.startswith("'") and input_folder.endswith("'")):
        input_folder = input_folder[1:-1]
    
    # Jalankan optimasi
    optimize_images(input_folder)