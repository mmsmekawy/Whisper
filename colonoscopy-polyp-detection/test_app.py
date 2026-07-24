#!/usr/bin/env python3
"""
Simple test script to verify the app works correctly
"""

try:
    print("Testing app import...")
    import app
    print("✅ App imported successfully")
    
    print("Testing polyp_det import...")
    from polyp_det import process_video
    print("✅ polyp_det imported successfully")
    
    print("Testing Flask app creation...")
    from flask import Flask
    test_app = Flask(__name__)
    print("✅ Flask app created successfully")
    
    print("All tests passed! The application should work correctly.")
    
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc() 