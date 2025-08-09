INFUTURE VPN bot package

Files:
- main.py       : bot code (uses polling via pyTelegramBotAPI)
- .env          : environment with tokens (already included)
- data/standard : .conf files to be issued (5 files included)
- data/premium.txt : premium VLESS keys (1 included)
- requirements.txt : dependencies
- runtime.txt   : suggests Python 3.10 on hosting platforms
- Procfile      : start command for Railway/Heroku-like services

Quick start (local):
1) python -m venv venv
2) source venv/bin/activate   (on Windows use venv\Scripts\activate)
3) pip install -r requirements.txt
4) python main.py

Set environment variables or edit .env accordingly.
