@echo off
title Parallel Web Crawler
color 0A
cls
echo.
echo           Parallel Web Crawler - 1 Click Setup
echo           ====================================
echo.

REM Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH
    echo.
    echo Please install Python from: https://python.org
    echo Make sure to check "Add Python to PATH" during installation
    echo.
    pause
    exit /b 1
)

echo [OK] Python is installed
echo.

REM Check if dependencies are installed
echo Checking dependencies...
python -c "import requests, bs4" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing required packages...
    pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies
        pause
        exit /b 1
    )
    echo [OK] Dependencies installed successfully!
) else (
    echo [OK] Dependencies are ready
)

echo.
echo Choose an option:
echo.
echo 1. Quick Start (Predefined searches)
echo 2. Custom Crawler (Your own settings)
echo 3. Help and Documentation
echo 4. Exit
echo.

set /p CHOICE="Enter your choice (1-4): "

if "%CHOICE%"=="1" (
    echo.
    echo Quick Start Options:
    echo.
    echo 1. Search Amazon for "electronics" (20 pages, 4 workers)
    echo 2. Search Amazon for "books" (30 pages, 6 workers)
    echo 3. Search Amazon for "clothing" (25 pages, 5 workers)
    echo.
    set /p QUICK_CHOICE="Choose quick option (1-3): "
    
    if "%QUICK_CHOICE%"=="1" (
        echo Starting: Electronics search on Amazon...
        python scraper.py -q "electronics" -w 4 -p 20 -u "https://www.amazon.in/"
    ) else if "%QUICK_CHOICE%"=="2" (
        echo Starting: Books search on Amazon...
        python scraper.py -q "books" -w 6 -p 30 -u "https://www.amazon.in/"
    ) else if "%QUICK_CHOICE%"=="3" (
        echo Starting: Clothing search on Amazon...
        python scraper.py -q "clothing" -w 5 -p 25 -u "https://www.amazon.in/"
    ) else (
        echo Invalid choice. Starting electronics search...
        python scraper.py -q "electronics" -w 4 -p 20 -u "https://www.amazon.in/"
    )
    
) else if "%CHOICE%"=="2" (
    echo.
    echo Custom Crawler Setup
    echo.
    
    REM Get user input
    set /p QUERY="Enter your search query: "
    if "%QUERY%"=="" (
        echo ERROR: Query cannot be empty
        pause
        exit /b 1
    )

    set /p WORKERS="Enter number of workers (default 8): "
    if "%WORKERS%"=="" set WORKERS=8

    set /p PAGES="Enter number of pages to crawl (default 50): "
    if "%PAGES%"=="" set PAGES=50

    set /p URL="Enter base URL (default https://www.amazon.in/): "
    if "%URL%"=="" set URL=https://www.amazon.in/

    echo.
    echo Starting crawler with:
    echo   Query: %QUERY%
    echo   Workers: %WORKERS%
    echo   Pages: %PAGES%
    echo   URL: %URL%
    echo.
    echo Press any key to start...
    pause >nul

    python scraper.py -q "%QUERY%" -w %WORKERS% -p %PAGES% -u "%URL%"
    
) else if "%CHOICE%"=="3" (
    echo.
    echo Help and Documentation:
    echo.
    echo This is a parallel web crawler with intelligent priority scoring.
    echo.
    echo Features:
    echo - Multi-threaded crawling for speed
    echo - Smart priority scoring based on your query
    echo - Automatic result storage in JSON format
    echo - Real-time progress tracking
    echo - Comprehensive error handling
    echo.
    echo Files created:
    echo - scraper.py - The main crawler script
    echo - requirements.txt - Required Python packages
    echo - run.bat - This launcher (double-click to run)
    echo.
    echo Output files are saved in the 'crawl_results' folder.
    echo.
    pause
    call run.bat
    
) else if "%CHOICE%"=="4" (
    echo.
    echo Goodbye!
    exit /b 0
    
) else (
    echo Invalid choice. Please try again.
    timeout /t 2 >nul
    call run.bat
)

echo.
echo ========================================
echo Crawling completed!
echo Check the 'crawl_results' folder for output files.
echo ========================================
echo.
pause
