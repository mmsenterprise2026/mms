-- ============================================================
-- MMS ENTERPRISES BILLING SOFTWARE - Supabase SQL Schema
-- Run this in Supabase SQL Editor
-- ============================================================

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- USERS TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT DEFAULT 'user' CHECK (role IN ('admin', 'user')),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================================
-- PRODUCTS TABLE (Vegetables & Flowers)
-- ============================================================
CREATE TABLE IF NOT EXISTS products (
    id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('vegetable', 'flower')),
    default_rate DECIMAL(10,2) DEFAULT 0.00,
    unit TEXT DEFAULT 'kg',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================================
-- BILLS TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS bills (
    id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
    bill_number TEXT UNIQUE NOT NULL,
    customer_name TEXT NOT NULL,
    customer_phone TEXT NOT NULL,
    bill_date DATE DEFAULT CURRENT_DATE,
    subtotal DECIMAL(12,2) DEFAULT 0.00,
    old_balance DECIMAL(12,2) DEFAULT 0.00,
    cash_paid DECIMAL(12,2) DEFAULT 0.00,
    amount_due DECIMAL(12,2) DEFAULT 0.00,
    total_words TEXT,
    notes TEXT,
    status TEXT DEFAULT 'active' CHECK (status IN ('active', 'cancelled', 'deleted')),
    created_by UUID REFERENCES users(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================================
-- BILL ITEMS TABLE (Vegetables & Flowers in bill)
-- ============================================================
CREATE TABLE IF NOT EXISTS bill_items (
    id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
    bill_id UUID REFERENCES bills(id) ON DELETE CASCADE,
    product_id UUID REFERENCES products(id) ON DELETE SET NULL,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    qty DECIMAL(10,3) NOT NULL DEFAULT 0,
    rate DECIMAL(10,2) NOT NULL DEFAULT 0,
    total DECIMAL(12,2) NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================================
-- BILL LUGGAGE TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS bill_luggage (
    id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
    bill_id UUID REFERENCES bills(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    qty DECIMAL(10,3) NOT NULL DEFAULT 0,
    rate DECIMAL(10,2) NOT NULL DEFAULT 0,
    total DECIMAL(12,2) NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ============================================================
-- CUSTOMERS TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS customers (
    id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT UNIQUE NOT NULL,
    outstanding_balance DECIMAL(12,2) DEFAULT 0.00,
    total_billed DECIMAL(12,2) DEFAULT 0.00,
    total_paid DECIMAL(12,2) DEFAULT 0.00,
    bill_count INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Link bills to customers
ALTER TABLE bills ADD COLUMN IF NOT EXISTS customer_id UUID REFERENCES customers(id);

-- ============================================================
-- INDEXES
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone);
CREATE INDEX IF NOT EXISTS idx_customers_name  ON customers(name);
CREATE INDEX IF NOT EXISTS idx_bills_date ON bills(bill_date);
CREATE INDEX IF NOT EXISTS idx_bills_customer ON bills(customer_name);
CREATE INDEX IF NOT EXISTS idx_bills_phone ON bills(customer_phone);
CREATE INDEX IF NOT EXISTS idx_bills_customer_id ON bills(customer_id);
CREATE INDEX IF NOT EXISTS idx_bill_items_bill ON bill_items(bill_id);
CREATE INDEX IF NOT EXISTS idx_bill_luggage_bill ON bill_luggage(bill_id);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);

-- ============================================================
-- SAMPLE ADMIN USER (password: admin123)
-- Replace the hash with actual bcrypt hash
-- ============================================================
INSERT INTO users (username, email, password_hash, role) VALUES
('admin', 'admin@mmsenterprises.com', 'pbkdf2:sha256:600000$placeholder', 'admin')
ON CONFLICT DO NOTHING;

-- ============================================================
-- SAMPLE PRODUCTS
-- ============================================================
INSERT INTO products (name, category, default_rate, unit) VALUES
-- Vegetables
('Tomato', 'vegetable', 40.00, 'kg'),
('Onion', 'vegetable', 30.00, 'kg'),
('Potato', 'vegetable', 25.00, 'kg'),
('Carrot', 'vegetable', 50.00, 'kg'),
('Cabbage', 'vegetable', 20.00, 'kg'),
('Brinjal', 'vegetable', 35.00, 'kg'),
('Lady Finger', 'vegetable', 45.00, 'kg'),
('Beans', 'vegetable', 60.00, 'kg'),
('Peas', 'vegetable', 80.00, 'kg'),
('Capsicum', 'vegetable', 70.00, 'kg'),
('Cucumber', 'vegetable', 25.00, 'kg'),
('Beetroot', 'vegetable', 30.00, 'kg'),
('Radish', 'vegetable', 20.00, 'kg'),
('Spinach', 'vegetable', 15.00, 'bundle'),
('Coriander', 'vegetable', 10.00, 'bundle'),
-- Flowers
('Rose', 'flower', 100.00, 'dozen'),
('Jasmine', 'flower', 50.00, 'meter'),
('Marigold', 'flower', 30.00, 'kg'),
('Lotus', 'flower', 150.00, 'dozen'),
('Chrysanthemum', 'flower', 80.00, 'dozen'),
('Sunflower', 'flower', 120.00, 'dozen'),
('Lily', 'flower', 200.00, 'dozen'),
('Tuberose', 'flower', 60.00, 'bundle'),
('Anthurium', 'flower', 250.00, 'dozen'),
('Gerbera', 'flower', 180.00, 'dozen')
ON CONFLICT DO NOTHING;
