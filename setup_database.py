"""
Database Setup Script for Supabase
Script ini membuat tabel users di Supabase dan migrasi data dari users.json (jika ada).
"""
import os
import json
from datetime import datetime
from supabase_config import get_supabase_client


# SQL untuk membuat tabel users
CREATE_USERS_TABLE_SQL = """
-- Tabel untuk menyimpan user authentication
CREATE TABLE IF NOT EXISTS users (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    username VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    last_login TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN DEFAULT TRUE
);

-- Index untuk performa query
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_created_at ON users(created_at);

-- Enable Row Level Security (RLS)
ALTER TABLE users ENABLE ROW LEVEL SECURITY;

-- Policy: Allow public read access (untuk login)
DROP POLICY IF EXISTS "Allow public read access" ON users;
CREATE POLICY "Allow public read access" 
ON users FOR SELECT 
USING (true);

-- Policy: Allow public insert (untuk registrasi)
DROP POLICY IF EXISTS "Allow public insert" ON users;
CREATE POLICY "Allow public insert" 
ON users FOR INSERT 
WITH CHECK (true);

-- Function untuk auto-update updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Trigger untuk auto-update updated_at
DROP TRIGGER IF EXISTS update_users_updated_at ON users;
CREATE TRIGGER update_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();
"""


# SQL untuk membuat tabel conversion_history (opsional - untuk menyimpan riwayat konversi)
CREATE_HISTORY_TABLE_SQL = """
-- Tabel untuk menyimpan riwayat konversi RE to DFA
CREATE TABLE IF NOT EXISTS conversion_history (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    regex_input TEXT NOT NULL,
    augmented_regex TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    total_states INTEGER,
    total_positions INTEGER,
    metadata JSONB
);

-- Index untuk performa
CREATE INDEX IF NOT EXISTS idx_history_user_id ON conversion_history(user_id);
CREATE INDEX IF NOT EXISTS idx_history_created_at ON conversion_history(created_at DESC);

-- Enable RLS
ALTER TABLE conversion_history ENABLE ROW LEVEL SECURITY;

-- Policy: Users can only see their own history
DROP POLICY IF EXISTS "Users can view own history" ON conversion_history;
CREATE POLICY "Users can view own history" 
ON conversion_history FOR SELECT 
USING (auth.uid() = user_id OR user_id IS NULL);

-- Policy: Users can insert their own records
DROP POLICY IF EXISTS "Users can insert own history" ON conversion_history;
CREATE POLICY "Users can insert own history" 
ON conversion_history FOR INSERT 
WITH CHECK (auth.uid() = user_id OR user_id IS NULL);
"""


def setup_database():
    """Setup database schema di Supabase."""
    print("=" * 70)
    print("Supabase Database Setup")
    print("=" * 70)
    print()
    
    try:
        client = get_supabase_client()
        print("✓ Connected to Supabase")
        print()
        
        # Note: Supabase Python client tidak support raw SQL execution
        # Anda perlu menjalankan SQL ini melalui Supabase Dashboard > SQL Editor
        
        print("⚠ PERHATIAN:")
        print("Supabase Python client tidak mendukung eksekusi SQL langsung.")
        print()
        print("Silakan jalankan SQL berikut di Supabase Dashboard:")
        print("1. Buka https://app.supabase.com/")
        print("2. Pilih project Anda")
        print("3. Ke SQL Editor (ikon database di sidebar)")
        print("4. Buat New Query")
        print("5. Copy-paste SQL di bawah ini dan RUN")
        print()
        print("-" * 70)
        print("SQL UNTUK TABEL USERS:")
        print("-" * 70)
        print(CREATE_USERS_TABLE_SQL)
        print()
        print("-" * 70)
        print("SQL UNTUK TABEL CONVERSION HISTORY (OPSIONAL):")
        print("-" * 70)
        print(CREATE_HISTORY_TABLE_SQL)
        print()
        print("-" * 70)
        print()
        
        # Simpan SQL ke file untuk kemudahan
        sql_file = "supabase_schema.sql"
        with open(sql_file, "w", encoding="utf-8") as f:
            f.write("-- Supabase Database Schema\n")
            f.write("-- Generated at: " + datetime.now().isoformat() + "\n\n")
            f.write("-- Users Table\n")
            f.write(CREATE_USERS_TABLE_SQL)
            f.write("\n\n-- Conversion History Table (Optional)\n")
            f.write(CREATE_HISTORY_TABLE_SQL)
        
        print(f"✓ SQL schema disimpan ke file: {sql_file}")
        print()
        
        # Migrate data dari users.json jika ada
        migrate_from_json(client)
        
    except Exception as e:
        print(f"✗ Error: {str(e)}")
        return False
    
    print("=" * 70)
    return True


def migrate_from_json(client):
    """Migrate existing users dari users.json ke Supabase."""
    users_file = "users.json"
    
    if not os.path.exists(users_file):
        print("ℹ File users.json tidak ditemukan (tidak ada data untuk migrasi)")
        return
    
    try:
        with open(users_file, "r", encoding="utf-8") as f:
            users_data = json.load(f)
        
        if not users_data:
            print("ℹ File users.json kosong")
            return
        
        print(f"📦 Ditemukan {len(users_data)} user di users.json")
        print("Memulai migrasi...")
        print()
        
        migrated = 0
        skipped = 0
        
        for username, password_hash in users_data.items():
            try:
                # Check apakah user sudah ada
                existing = client.table("users").select("username").eq("username", username).execute()
                
                if existing.data:
                    print(f"  ⊘ {username} - sudah ada di database")
                    skipped += 1
                    continue
                
                # Insert user baru
                result = client.table("users").insert({
                    "username": username,
                    "password_hash": password_hash,
                    "is_active": True
                }).execute()
                
                print(f"  ✓ {username} - berhasil dimigrasikan")
                migrated += 1
                
            except Exception as e:
                print(f"  ✗ {username} - gagal: {str(e)}")
        
        print()
        print(f"Migrasi selesai: {migrated} user ditambahkan, {skipped} user dilewati")
        print()
        
        # Backup users.json
        if migrated > 0:
            backup_file = f"users.json.backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            os.rename(users_file, backup_file)
            print(f"✓ File users.json di-backup ke: {backup_file}")
        
    except Exception as e:
        print(f"✗ Error migrasi: {str(e)}")


def test_database():
    """Test apakah tabel users sudah dibuat dengan benar."""
    print()
    print("Testing database...")
    
    try:
        client = get_supabase_client()
        
        # Try to select from users table
        result = client.table("users").select("*").limit(1).execute()
        
        print("✓ Tabel 'users' tersedia dan dapat diakses")
        
        # Count users
        count_result = client.table("users").select("*", count="exact").execute()
        user_count = count_result.count if hasattr(count_result, 'count') else len(count_result.data)
        
        print(f"✓ Total users di database: {user_count}")
        
        return True
        
    except Exception as e:
        error_msg = str(e)
        if "relation" in error_msg.lower() and "does not exist" in error_msg.lower():
            print("✗ Tabel 'users' belum dibuat")
            print("  Silakan jalankan SQL schema di Supabase Dashboard terlebih dahulu")
        else:
            print(f"✗ Error: {error_msg}")
        return False


if __name__ == "__main__":
    setup_database()
    test_database()
