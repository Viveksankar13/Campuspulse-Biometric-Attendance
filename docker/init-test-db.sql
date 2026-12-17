SELECT 'CREATE DATABASE attendance_test_db'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'attendance_test_db')\gexec
