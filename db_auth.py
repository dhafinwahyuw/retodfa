"""
Database Auth Helper Module (Supabase-backed)
Menyediakan fungsi-fungsi untuk autentikasi user menggunakan Supabase.
CATATAN: Nama file sengaja db_auth.py agar tidak bentrok dengan package 'supabase_auth' milik library Supabase.
"""
import hashlib
from typing import Optional, Tuple
from supabase_config import get_supabase_client


def hash_password(password: str) -> str:
    """Hash password menggunakan SHA-256."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def register_user(username: str, password: str) -> Tuple[bool, str]:
    """
    Register user baru ke Supabase.
    
    Args:
        username: Username yang ingin didaftarkan
        password: Password plaintext (akan di-hash)
    
    Returns:
        (success, message) - True jika berhasil, False jika gagal beserta pesan error
    """
    try:
        # Validasi input
        if not username or not password:
            return False, "Username dan password harus diisi"
        
        if len(username) < 3:
            return False, "Username minimal 3 karakter"
        
        if len(password) < 6:
            return False, "Password minimal 6 karakter"
        
        client = get_supabase_client()
        
        # Check apakah username sudah ada
        existing = client.table("users").select("username").eq("username", username).execute()
        
        if existing.data:
            return False, "Username sudah dipakai. Pilih username lain."
        
        # Hash password
        password_hash = hash_password(password)
        
        # Insert user baru
        result = client.table("users").insert({
            "username": username,
            "password_hash": password_hash,
            "is_active": True
        }).execute()
        
        if result.data:
            return True, "Akun berhasil dibuat!"
        else:
            return False, "Gagal membuat akun"
        
    except Exception as e:
        error_msg = str(e)
        if "unique constraint" in error_msg.lower():
            return False, "Username sudah dipakai"
        return False, f"Error: {error_msg}"


def login_user(username: str, password: str) -> Tuple[bool, str, Optional[dict]]:
    """
    Login user dan verifikasi credentials.
    
    Args:
        username: Username
        password: Password plaintext
    
    Returns:
        (success, message, user_data) - True jika berhasil dengan data user, False jika gagal
    """
    try:
        # Validasi input
        if not username or not password:
            return False, "Username dan password harus diisi", None
        
        client = get_supabase_client()
        
        # Cari user berdasarkan username
        result = client.table("users").select("*").eq("username", username).execute()
        
        if not result.data:
            return False, "Akun belum terdaftar. Silakan Sign Up terlebih dahulu.", None
        
        user = result.data[0]
        
        # Verifikasi password
        password_hash = hash_password(password)
        
        if user["password_hash"] != password_hash:
            return False, "Password salah", None
        
        # Check apakah akun aktif
        if not user.get("is_active", True):
            return False, "Akun tidak aktif", None
        
        # Update last_login
        try:
            client.table("users").update({
                "last_login": "now()"
            }).eq("id", user["id"]).execute()
        except:
            pass  # Tidak critical jika gagal update last_login
        
        # Return user data (tanpa password hash)
        user_data = {
            "id": user["id"],
            "username": user["username"],
            "created_at": user.get("created_at"),
            "last_login": user.get("last_login")
        }
        
        return True, "Login berhasil!", user_data
        
    except Exception as e:
        return False, f"Error: {str(e)}", None


def get_user_by_username(username: str) -> Optional[dict]:
    """
    Ambil data user berdasarkan username.
    
    Args:
        username: Username yang dicari
    
    Returns:
        User data dict atau None jika tidak ditemukan
    """
    try:
        client = get_supabase_client()
        
        result = client.table("users").select("id, username, created_at, last_login, is_active").eq("username", username).execute()
        
        if result.data:
            return result.data[0]
        return None
        
    except Exception as e:
        print(f"Error getting user: {str(e)}")
        return None


def get_user_by_id(user_id: str) -> Optional[dict]:
    """
    Ambil data user berdasarkan ID.
    
    Args:
        user_id: UUID user
    
    Returns:
        User data dict atau None jika tidak ditemukan
    """
    try:
        client = get_supabase_client()
        
        result = client.table("users").select("id, username, created_at, last_login, is_active").eq("id", user_id).execute()
        
        if result.data:
            return result.data[0]
        return None
        
    except Exception as e:
        print(f"Error getting user: {str(e)}")
        return None


def update_password(username: str, old_password: str, new_password: str) -> Tuple[bool, str]:
    """
    Update password user.
    
    Args:
        username: Username
        old_password: Password lama
        new_password: Password baru
    
    Returns:
        (success, message)
    """
    try:
        # Validasi password baru
        if len(new_password) < 6:
            return False, "Password baru minimal 6 karakter"
        
        # Verifikasi login dengan password lama
        success, msg, user_data = login_user(username, old_password)
        
        if not success:
            return False, "Password lama salah"
        
        # Hash password baru
        new_password_hash = hash_password(new_password)
        
        client = get_supabase_client()
        
        # Update password
        result = client.table("users").update({
            "password_hash": new_password_hash
        }).eq("username", username).execute()
        
        if result.data:
            return True, "Password berhasil diubah"
        else:
            return False, "Gagal mengubah password"
        
    except Exception as e:
        return False, f"Error: {str(e)}"


def deactivate_user(username: str) -> Tuple[bool, str]:
    """
    Nonaktifkan user (soft delete).
    
    Args:
        username: Username yang akan dinonaktifkan
    
    Returns:
        (success, message)
    """
    try:
        client = get_supabase_client()
        
        result = client.table("users").update({
            "is_active": False
        }).eq("username", username).execute()
        
        if result.data:
            return True, "User berhasil dinonaktifkan"
        else:
            return False, "User tidak ditemukan"
        
    except Exception as e:
        return False, f"Error: {str(e)}"


# Test functions
if __name__ == "__main__":
    print("=" * 70)
    print("Supabase Auth Module Test")
    print("=" * 70)
    print()
    
    # Test connection
    try:
        from supabase_config import test_supabase_connection
        
        success, message = test_supabase_connection()
        print(f"Connection Test: {'✓' if success else '✗'} {message}")
        print()
        
        if not success:
            print("Silakan setup Supabase terlebih dahulu (lihat README)")
            exit(1)
        
        # Interactive test
        print("Menu:")
        print("1. Test Register")
        print("2. Test Login")
        print("3. Get User Info")
        print()
        
        choice = input("Pilih (1-3): ").strip()
        
        if choice == "1":
            username = input("Username: ").strip()
            password = input("Password: ").strip()
            
            success, msg = register_user(username, password)
            print(f"\n{'✓' if success else '✗'} {msg}")
        
        elif choice == "2":
            username = input("Username: ").strip()
            password = input("Password: ").strip()
            
            success, msg, user_data = login_user(username, password)
            print(f"\n{'✓' if success else '✗'} {msg}")
            
            if success and user_data:
                print(f"\nUser Data:")
                print(f"  ID: {user_data['id']}")
                print(f"  Username: {user_data['username']}")
                print(f"  Created: {user_data.get('created_at', 'N/A')}")
        
        elif choice == "3":
            username = input("Username: ").strip()
            
            user = get_user_by_username(username)
            if user:
                print(f"\n✓ User ditemukan:")
                print(f"  ID: {user['id']}")
                print(f"  Username: {user['username']}")
                print(f"  Active: {user.get('is_active', True)}")
                print(f"  Created: {user.get('created_at', 'N/A')}")
                print(f"  Last Login: {user.get('last_login', 'N/A')}")
            else:
                print(f"\n✗ User tidak ditemukan")
        
    except Exception as e:
        print(f"✗ Error: {str(e)}")
    
    print()
    print("=" * 70)
