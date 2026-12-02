"""
Supabase Configuration and Client Setup
Mengelola koneksi ke Supabase dengan aman menggunakan environment variables.
"""
import os
from typing import Optional
from dotenv import load_dotenv

# Load environment variables dari .env file
load_dotenv()


class SupabaseConfig:
    """Configuration class untuk Supabase credentials."""
    
    def __init__(self):
        self.url: Optional[str] = os.getenv("SUPABASE_URL")
        self.anon_key: Optional[str] = os.getenv("SUPABASE_ANON_KEY")
        self.service_role_key: Optional[str] = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        self.database_url: Optional[str] = os.getenv("DATABASE_URL")
    
    def is_configured(self) -> bool:
        """Check apakah Supabase sudah dikonfigurasi dengan benar."""
        return bool(self.url and self.anon_key)
    
    def validate(self) -> tuple[bool, str]:
        """
        Validasi konfigurasi Supabase.
        Returns: (is_valid, error_message)
        """
        if not self.url:
            return False, "SUPABASE_URL tidak ditemukan di .env"
        
        if not self.anon_key:
            return False, "SUPABASE_ANON_KEY tidak ditemukan di .env"
        
        if not self.url.startswith("https://"):
            return False, "SUPABASE_URL harus dimulai dengan https://"
        
        if "supabase.co" not in self.url:
            return False, "SUPABASE_URL tidak valid (harus mengandung 'supabase.co')"
        
        return True, ""


def get_supabase_client():
    """
    Membuat dan mengembalikan Supabase client.
    
    Returns:
        Supabase client instance atau None jika tidak dikonfigurasi.
    
    Raises:
        ValueError: Jika konfigurasi tidak valid.
    """
    config = SupabaseConfig()
    
    is_valid, error_msg = config.validate()
    if not is_valid:
        raise ValueError(f"Konfigurasi Supabase tidak valid: {error_msg}")
    
    try:
        from supabase import create_client, Client
        
        client: Client = create_client(config.url, config.anon_key)
        return client
    except ImportError:
        raise ImportError(
            "Package 'supabase' belum terinstall. "
            "Jalankan: pip install supabase python-dotenv"
        )
    except Exception as e:
        raise RuntimeError(f"Gagal membuat Supabase client: {str(e)}")


def test_supabase_connection() -> tuple[bool, str]:
    """
    Test koneksi ke Supabase.
    
    Returns:
        (success, message) - True jika berhasil, False jika gagal beserta pesan error.
    """
    try:
        client = get_supabase_client()
        
        # Test simple query - coba akses tabel (akan error jika tabel tidak ada, tapi koneksi OK)
        # Ini hanya test koneksi, bukan test tabel
        response = client.table("users").select("*").limit(0).execute()
        
        return True, "Koneksi ke Supabase berhasil!"
    
    except ValueError as e:
        return False, str(e)
    except ImportError as e:
        return False, str(e)
    except Exception as e:
        error_msg = str(e)
        # PGRST205 = tabel belum ada, tapi koneksi & auth berhasil
        if "PGRST205" in error_msg or ("relation" in error_msg.lower() and "does not exist" in error_msg.lower()):
            return True, "Koneksi berhasil! (Tabel belum dibuat, jalankan setup_database.py)"
        return False, f"Error koneksi: {error_msg}"


if __name__ == "__main__":
    # Test script untuk check konfigurasi
    print("=" * 60)
    print("Supabase Configuration Test")
    print("=" * 60)
    print()
    
    config = SupabaseConfig()
    
    print(f"SUPABASE_URL: {'✓ Set' if config.url else '✗ Not set'}")
    print(f"SUPABASE_ANON_KEY: {'✓ Set' if config.anon_key else '✗ Not set'}")
    print(f"DATABASE_URL: {'✓ Set' if config.database_url else '○ Optional (not set)'}")
    print()
    
    is_valid, error_msg = config.validate()
    if is_valid:
        print("✓ Konfigurasi valid!")
        print()
        print("Testing connection...")
        success, message = test_supabase_connection()
        print(f"{'✓' if success else '✗'} {message}")
    else:
        print(f"✗ {error_msg}")
        print()
        print("Cara setup:")
        print("1. Copy .env.example ke .env")
        print("2. Buka https://app.supabase.com/")
        print("3. Pilih project Anda")
        print("4. Ke Settings > API")
        print("5. Copy Project URL dan anon public key ke file .env")
    
    print()
    print("=" * 60)
