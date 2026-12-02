-- Supabase Database Schema
-- Generated: 2026-12-01T14:59:19.535924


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
