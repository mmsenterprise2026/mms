import os
from dotenv import load_dotenv
from supabase import create_client, Client
from werkzeug.security import generate_password_hash

load_dotenv()

url = os.environ.get('SUPABASE_URL')
key = os.environ.get('SUPABASE_KEY')

print(f"Connecting to Supabase at: {url}")

try:
    supabase: Client = create_client(url, key)
    
    # 1. Check if users table exists and get all users
    res = supabase.table('users').select('*').execute()
    users = res.data
    
    print(f"\n--- FOUND {len(users)} USERS IN DATABASE ---")
    for u in users:
        print(f"Username: {u['username']}, Email: {u['email']}, Active: {u['is_active']}")
    
    if len(users) == 0:
        print("\n[!] NO USERS FOUND! Inserting default admin...")
        # Insert admin
        supabase.table('users').insert({
            'username': 'admin',
            'email': 'admin@mmsenterprises.com',
            'password_hash': generate_password_hash('admin123'),
            'role': 'admin',
            'is_active': True
        }).execute()
        print("✅ Created 'admin' user with password 'admin123'")
    else:
        # Force update admin password to admin123
        print("\n[!] Force updating 'admin' password...")
        supabase.table('users').update({
            'password_hash': generate_password_hash('admin123'),
            'is_active': True
        }).eq('username', 'admin').execute()
        print("✅ Successfully reset 'admin' password to 'admin123'")
        
except Exception as e:
    print(f"\n❌ ERROR CONNECTING TO SUPABASE: {str(e)}")
    print("This means the schema might not be created in Supabase yet.")
