import tkinter as tk
from tkinter import ttk
import winsound
from datetime import datetime
import json

class SignalPanel:
    """
    Lightweight Overlay for HFT Signals.
    Designed to sit on top of Bookmap/Browsers with zero resource impact.
    """
    def __init__(self, symbol="BTC", title="Superior Trade Signals"):
        self.root = tk.Tk()
        self.symbol = symbol
        self.root.title(f"{title} - {symbol}")
        self.root.geometry("350x400")
        self.root.attributes("-topmost", True)  # Always on top
        self.root.configure(bg="#121212")
        
        # Style
        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.style.configure("Treeview", 
                             background="#1e1e1e", 
                             foreground="#e0e0e0", 
                             fieldbackground="#1e1e1e",
                             font=("Consolas", 10))
        self.style.map("Treeview", background=[('selected', '#3d3d3d')])

        # Header
        self.label = tk.Label(self.root, text=f"LIVE SIGNALS: {symbol}", bg="#121212", fg="#00ffcc", font=("Arial", 10, "bold"))
        self.label.pack(pady=5)

        # Signal List
        self.tree = ttk.Treeview(self.root, columns=("Time", "Signal"), show='headings', height=15)
        self.tree.heading("Time", text="TIME")
        self.tree.heading("Signal", text="SIGNAL")
        self.tree.column("Time", width=80, anchor='center')
        self.tree.column("Signal", width=250)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Audio Config
        self.audio_enabled = False

    def add_signal(self, signal_text, urgency="normal"):
        """Adds a signal to the log and triggers audio."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        # Insert at top
        item_id = self.tree.insert("", 0, values=(timestamp, signal_text))
        
        # Color coding
        if "CONFIRMED" in signal_text or "BREAKOUT" in signal_text:
            self.tree.tag_configure('high', foreground="#ff4444")
            self.tree.item(item_id, tags=('high',))
            if self.audio_enabled:
                winsound.Beep(1000, 200) # High urgency beep
        else:
            if self.audio_enabled:
                winsound.Beep(600, 100)  # Low urgency bloop

        # Keep only last 50
        if len(self.tree.get_children()) > 50:
            self.tree.delete(self.tree.get_children()[-1])

    def run(self):
        """Starts the UI loop."""
        self.root.mainloop()

# --- TEST MODE ---
if __name__ == "__main__":
    # This block allows you to see the panel immediately
    panel = SignalPanel()
    
    # Live telemetry polling with mock fallback
    last_event_text = [None]
    def poll_signals():
        import urllib.request, json
        try:
            req = urllib.request.Request("http://127.0.0.1:8765/api/telemetry?symbol=" + panel.symbol, headers={'User-Agent': 'SignalPanel'})
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                alerts = data.get("recent_alerts") or data.get("alerts") or []
                if alerts:
                    latest = alerts[-1].get("text", "")
                    if latest and latest != last_event_text[0]:
                        last_event_text[0] = latest
                        panel.add_signal(latest, urgency="high" if "ALARM" in latest else "normal")
        except Exception:
            # Fallback mock demo if server is offline
            import random
            msgs = [
                "ABSORPTION at Bid Wall (Defended)",
                "VPIN Benign (Orderflow Balanced)",
                "REVERSAL_CONFIRMED (Bullish Exhaustion)",
                "DRIFT_STALL (Lead-Lag Divergence)",
                "VOLATILITY_EXPANSION Detected"
            ]
            panel.add_signal(random.choice(msgs))
        panel.root.after(2500, poll_signals)

    panel.root.after(1000, poll_signals)
    print("Signal Panel is running. It will appear on your taskbar/screen.")
    panel.run()
