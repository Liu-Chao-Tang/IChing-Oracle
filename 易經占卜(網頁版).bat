@echo off 
chcp 65001 >nul 
cd /d "C:\\Users\\estor\\Desktop\\IChing\_Oracle" 
streamlit run app.py 
if errorlevel 1 pause