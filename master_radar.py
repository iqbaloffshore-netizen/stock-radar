import pandas as pd, datetime, feedparser, requests, os, re, logging, time, random
import yfinance as yf
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor

logging.getLogger('yfinance').setLevel(logging.CRITICAL)

TG_TOKEN = "9090083594:AAEx5b0stvrE_74K8eQvIi2nOcBdZnStri8"
TG_CHAT = "5231255872"

# === 1. TELEGRAM SENDER (Clean Text + Chunking) ===
def send_telegram(msg):
    try:
        chunks = [msg[i:i+3800] for i in range(0, len(msg), 3800)]
        for i, chunk in enumerate(chunks):
            text = chunk if len(chunks) == 1 else f"<b>Part {i+1}/{len(chunks)}</b>\n\n{chunk}"
            requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage", 
                          data={"chat_id": TG_CHAT, "text": text, "parse_mode": "HTML"}, timeout=15)
            time.sleep(1)
        print("✅ Message sent to Telegram")
    except Exception as e:
        print(f"❌ Telegram failed: {e}")

def get_sentiment(title):
    pos = ["buy", "upgrade", "growth", "profit", "approval", "hike", "positive", "bullish", "surge", "gain", "won", "secured", "raises", "beat"]
    neg = ["sell", "downgrade", "loss", "ban", "warning", "crash", "negative", "bearish", "fraud", "scam", "fall", "probe", "cut", "slump"]
    t = title.lower()
    score = sum(1 for w in pos if w in t) - sum(1 for w in neg if w in t)
    return "🟢" if score > 0 else ("🔴" if score < 0 else "⚪")

# === 2. NEWS TO STOCK MAPPER (The "Connect the Dots" Logic) ===
NEWS_STOCK_MAP = {
    "rbi": ["HDFCBANK", "ICICIBANK", "SBIN"],
    "repo": ["HDFCBANK", "ICICIBANK", "SBIN"],
    "inflation": ["HDFCBANK", "ICICIBANK", "SBIN", "ITC"],
    "pli": ["DIXON", "KAYNES", "TATAPOWER"],
    "solar": ["TATAPOWER", "ADANIGREEN", "DIXON"],
    "defence": ["HAL", "BEL"],
    "order": ["HAL", "BEL", "LT", "RVNL"],
    "tender": ["HAL", "BEL", "LT", "RVNL"],
    "gati shakti": ["LT", "RVNL", "ACC"],
    "infra": ["LT", "RVNL", "ACC", "TATASTEEL"],
    "rail": ["RVNL", "LT"],
    "fii": ["RELIANCE", "HDFCBANK", "ICICIBANK", "TCS"],
    "dii": ["RELIANCE", "HDFCBANK", "ICICIBANK", "TCS"],
    "bank": ["HDFCBANK", "ICICIBANK", "SBIN"],
    "auto": ["TATAMOTORS", "M&M"],
    "ev": ["TATAMOTORS", "M&M", "TATAPOWER"],
    "oil": ["ONGC", "OIL", "GAIL", "RELIANCE"],
    "crude": ["ONGC", "OIL", "GAIL", "RELIANCE", "ASIANPAINT", "MRF"],
    "ai": ["TCS", "INFY"],
    "tech": ["TCS", "INFY"],
    "steel": ["TATASTEEL", "JSWSTEEL", "SAIL"],
    "metal": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL"]
}

# === 3. STOCK DATA FETCHER (Yahoo Finance + Reasons) ===
def get_stock_data(symbol):
    try:
        time.sleep(random.uniform(0.2, 0.5))
        df = yf.download(f"{symbol}.NS", period="6mo", progress=False)
        if df.empty or len(df) < 50: return None
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
        
        cp = round(float(df['Close'].iloc[-1]), 2)
        sma20 = round(float(df['Close'].rolling(20).mean().iloc[-1]), 2)
        sma50 = round(float(df['Close'].rolling(50).mean().iloc[-1]), 2)
        
        tr = abs(df['High'] - df['Low']).tail(14).mean()
        atr = float(tr) if not pd.isna(tr) else cp * 0.02
        sl = round(cp - (2 * atr), 2)
        tgt = round(cp + (3 * atr), 2)
        
        sig = "HOLD"
        if cp > sma20 > sma50: sig = "BUY"
        elif cp < sma20: sig = "SELL"
        
        curr = df.iloc[-1]
        body = abs(float(curr['Close']) - float(curr['Open']))
        rng = float(curr['High']) - float(curr['Low'])
        pat = "Normal"
        if rng > 0 and (body / rng) < 0.15: pat = "Doji (Confusion)"
        elif (min(float(curr['Open']), float(curr['Close'])) - float(curr['Low'])) > (2 * body): pat = "Hammer (Reversal)"
        
        avg_vol = df['Volume'].tail(10).mean()
        today_vol = df['Volume'].iloc[-1]
        stealth = "Smart Money" if today_vol > (avg_vol * 1.5) else "Normal"
        
        # Position Sizing for ₹2000 Profit
        profit_per_share = tgt - cp
        risk_per_share = cp - sl
        shares_for_target = int(2000 / profit_per_share) if profit_per_share > 0 else 0
        max_loss = int(shares_for_target * risk_per_share) if shares_for_target > 0 else 0
        
        # Budget Tag
        budget_tag = "💰 Budget Pick" if cp < 1500 else ""
        
        return {
            "Name": symbol, "Price": cp, "Signal": sig, "Pattern": pat, "Stealth": stealth,
            "SL": sl, "Target": tgt, "Shares": shares_for_target, "MaxLoss": max_loss,
            "BudgetTag": budget_tag
        }
    except:
        return None

# === 4. MAIN EXECUTION ===
try:
    print("🔄 Starting Ultimate Desi DTrader (News-Mapped Version)...")
    
    # Watchlist
    base_stocks = [
        "TATASTEEL", "JSWSTEEL", "ACC", "HDFCBANK", "ICICIBANK", "SBIN",
        "TATAPOWER", "ADANIGREEN", "HAL", "BEL", "LT", "RVNL",
        "M&M", "KAYNES", "DIXON", "RELIANCE", "TCS",
        "HINDALCO", "VEDL", "TITAN", "SAIL", "NMDC", "TATAMOTORS",
        "APOLLOPIPE", "RATNAMANI", "ONGC", "OIL", "GAIL",
        "ASIANPAINT", "MRF", "APOLLOTYRE", "INDIGO", "HINDUNILVR",
        "MARICO", "NESTLEIND", "BRITANNIA", "DALMIASUG", "RENUKA", "UPL",
        "KRBL", "LTFOODS", "DABUR", "SENCO", "RAJESHEXPO", "PATANJALI",
        "GODREJAGRO", "BALRAMCHIN", "KALYANKJIL", "ZOMATO", "IRFC", "SUZLON"
    ]
    
    market_data = [d for s in base_stocks if (d := get_stock_data(s))]
    
    # Separate Affordable vs Large Cap for better display
    affordable = [d for d in market_data if d['Price'] < 1500]
    large_cap = [d for d in market_data if d['Price'] >= 1500]
    
    # Sort by Signal Strength (BUY first)
    affordable.sort(key=lambda x: (0 if x['Signal'] == 'BUY' else 1, x['Price']))
    large_cap.sort(key=lambda x: (0 if x['Signal'] == 'BUY' else 1, x['Price']))
    
    msg = f"<b>🔥 ULTIMATE DESI DTRADER</b> ({datetime.datetime.now().strftime('%d-%b %I:%M %p')})\n\n"
    
    # --- STOCKS SECTION ---
    msg += "<b>🟢 BUY/ADD (Chadhta Suraj):</b>\n"
    count = 0
    for r in affordable[:5] + large_cap[:3]: # Top 5 cheap + Top 3 large
        if r['Signal'] == 'BUY':
            msg += f"• <b>{r['Name']}</b> @ ₹{r['Price']} | {r['Pattern']} | {r['Stealth']} {r['BudgetTag']}\n"
            msg += f"  🎯 T: ₹{r['Target']} | 🛑 SL: ₹{r['SL']} | 📦 For ₹2k Profit: {r['Shares']} Shares (Max Loss: ₹{r['MaxLoss']})\n"
            msg += f"  🔗 <a href='https://www.screener.in/company/{r['Name']}/'>Screener</a>\n\n"
            count += 1
    if count == 0: msg += "  (No strong BUY signals today. Wait for setup.)\n\n"

    msg += "<b>🔴 SELL/AVOID:</b>\n"
    count = 0
    for r in affordable[:3] + large_cap[:3]:
        if r['Signal'] == 'SELL':
            msg += f"• <b>{r['Name']}</b> @ ₹{r['Price']} | {r['Pattern']}\n"
            msg += f"  🛑 SL: ₹{r['SL']} | 📦 For ₹2k Profit: {r['Shares']} Shares\n\n"
            count += 1
    if count == 0: msg += "  (No strong SELL signals.)\n\n"

    # --- NEWS & SCHEME RADAR (WITH MAPPING) ---
    feeds = [
        "https://pib.gov.in/rssfeed.aspx", "https://www.rbi.org.in/scripts/notifications/rss.xml",
        "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "https://news.google.com/rss/search?q=India+Budget+OR+PLI+Scheme+OR+Capex+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=RBI+Repo+Rate+OR+Inflation+Data+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=Defence+Tender+OR+HAL+Order+OR+BEL+Contract+when:1d&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=FII+DII+Data+OR+Foreign+Investment+India+when:1d&hl=en-IN&gl=IN&ceid=IN:en"
    ]
    
    news_alerts, policy_alerts, scheme_alerts, inst_alerts = [], [], [], []
    
    def fetch_feed(u):
        try: return feedparser.parse(u).entries[:3]
        except: return []

    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(fetch_feed, feeds))

    for entries in results:
        for e in entries:
            t = e.title.lower()
            sent = get_sentiment(e.title)
            
            # Find related stocks
            related = []
            for keyword, stocks in NEWS_STOCK_MAP.items():
                if keyword in t:
                    related.extend(stocks)
            related = list(set(related))[:4] # Max 4 stocks
            stock_text = f"👉 <b>Watch:</b> {', '.join(related)}" if related else ""
            
            # Categorize
            if "fii" in t or "dii" in t:
                inst_alerts.append(f"🔵 {sent} {e.title}\n   {stock_text}")
            elif "rbi" in t or "repo" in t or "sebi" in t:
                policy_alerts.append(f"🏛️ {sent} {e.title}\n   {stock_text}")
            elif "pli" in t or "solar" in t or "gati" in t or "scheme" in t:
                scheme_alerts.append(f"🇮🇳 {sent} {e.title}\n   {stock_text}")
            else:
                news_alerts.append(f"📰 {sent} {e.title}\n   {stock_text}")

    # --- FORMAT NEWS SECTIONS ---
    if scheme_alerts:
        msg += "<b>🇮🇳 GOVT SCHEMES:</b>\n" + "\n".join(scheme_alerts[:3]) + "\n\n"
    if policy_alerts:
        msg += "<b>🏛️ POLICY:</b>\n" + "\n".join(policy_alerts[:3]) + "\n\n"
    if news_alerts:
        msg += "<b>📰 NEWS:</b>\n" + "\n".join(news_alerts[:4]) + "\n\n"
    if inst_alerts:
        msg += "<b>🔵 FII/DII:</b>\n" + "\n".join(inst_alerts[:3]) + "\n\n"

    # --- COMMODITY OCEAN ---
    macro_assets = {"GOLD": "GC=F", "SILVER": "SI=F", "CRUDE_OIL": "CL=F", "USD_INR": "USDINR=X", "STEEL": "STEEL=F"}
    macro_msg = ""
    for name, ticker in macro_assets.items():
        try:
            hist = yf.download(ticker, period="1mo", progress=False)["Close"]
            cl = hist.iloc[:, 0] if isinstance(hist, pd.DataFrame) else hist
            mom = ((float(cl.iloc[-1]) / float(cl.iloc[-5])) - 1) * 100
            trend = "📈 UP" if mom > 0 else "📉 DOWN"
            macro_msg += f"• {name}: {round(mom, 1)}% {trend}\n"
        except: pass
    
    if macro_msg:
        msg += "<b>🌍 MACRO & COMMODITY:</b>\n" + macro_msg + "\n"

    msg += "<b>💡 RULE:</b> Sirf CNC Delivery. Max ₹10k/trade. SL-M Mandatory. No Hope Trading."
    
    send_telegram(msg)
    print("✅ Done! Message sent.")

except Exception as e:
    error_msg = f"🚨 SYSTEM CRASHED!\nError: {str(e)}"
    print(error_msg)
    send_telegram(error_msg)
