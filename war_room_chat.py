"""
Interactive War Room Chat Terminal
==================================
A live, interactive chat assistant for crypto scalpers and orderflow traders.
Type commands or coin tickers to receive instant multi-agent consensus debates and position entries.
"""

import sys
import os
import time

# Ensure engine package is in python path
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

if current_dir not in sys.path:
    sys.path.insert(0, current_dir)
from war_room_debate import run_war_room_debate, print_debate_card
from scripts.telemetry_cli import generate_telemetry, format_cockpit_card

# ANSI Colors
C_RESET = "\033[0m"
C_BOLD = "\033[1m"
C_GREEN = "\033[92m"
C_RED = "\033[91m"
C_YELLOW = "\033[93m"
C_CYAN = "\033[96m"

def print_banner():
    print(f"""{C_CYAN}{C_BOLD}
╔══════════════════════════════════════════════════════════════════════════════╗
║               🏛️  SMART ORDERFLOW & SMC WAR ROOM CHAT                       ║
║          4-Agent Institutional Council for Real-Time Scalping               ║
╚══════════════════════════════════════════════════════════════════════════════╝{C_RESET}
Commands:
 • Type any coin ticker (e.g. {C_GREEN}BTC{C_RESET}, {C_GREEN}SOL{C_RESET}, {C_GREEN}ETH{C_RESET}) to run a full War Room Debate.
 • Type {C_YELLOW}telemetry BTC{C_RESET} (or {C_YELLOW}t BTC{C_RESET}) to view the raw orderbook telemetry card.
 • Type {C_RED}exit{C_RESET} or {C_RED}quit{C_RESET} to close this session.
──────────────────────────────────────────────────────────────────────────────
""")

def main():
    if sys.platform == "win32":
        os.system("color")
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
        except Exception:
            pass

    print_banner()

    while True:
        try:
            user_input = input(f"{C_BOLD}{C_CYAN}Trader > {C_RESET}").strip()
            if not user_input:
                continue

            cmd_lower = user_input.lower()
            if cmd_lower in ["exit", "quit", "q"]:
                print(f"{C_YELLOW}Exiting War Room Chat. Happy trading!{C_RESET}")
                break
            elif cmd_lower in ["help", "?"]:
                print_banner()
                continue

            parts = user_input.split()
            if parts[0].lower() in ["telemetry", "t", "raw"]:
                sym = parts[1] if len(parts) > 1 else "BTC"
                print(f"\n{C_YELLOW}Fetching live orderbook & tape telemetry for {sym.upper()}...{C_RESET}")
                t0 = time.time()
                data = generate_telemetry(symbol=sym)
                print(format_cockpit_card(data))
                print(f"{C_CYAN}[Fetched in {time.time()-t0:.2f}s]{C_RESET}\n")
            else:
                # Default to war room debate for the ticker
                sym = parts[0].replace("debate", "").strip()
                if not sym:
                    sym = "BTC"
                print(f"\n{C_YELLOW}Convening 4-Agent War Room Council for {sym.upper()}...{C_RESET}")
                t0 = time.time()
                res = run_war_room_debate(symbol=sym)
                print_debate_card(res)
                print(f"{C_CYAN}[Debate evaluated in {time.time()-t0:.2f}s]{C_RESET}\n")

        except KeyboardInterrupt:
            print(f"\n{C_YELLOW}Exiting War Room Chat. Goodbye!{C_RESET}")
            break
        except Exception as e:
            print(f"{C_RED}[Error]: {e}{C_RESET}\n")

if __name__ == "__main__":
    main()
