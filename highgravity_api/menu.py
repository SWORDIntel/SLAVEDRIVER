"""
HIGRAVITY CLI Menu
"""
import sys
import os
import argparse
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich.table import Table
from rich import print as rprint

# Add parent directory to path to ensure imports work
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from highgravity_api import cli_dashboard
from highgravity_api.windsurf_proxy import setup_windsurf_proxy
from highgravity_api.direct_backend import DirectBackendClient

console = Console()

def show_header():
    console.print(Panel.fit(
        "[bold magenta]HIGHGRAVITY API[/bold magenta]\n"
        "[cyan]Antigravity OAuth Rate Limit Debug Suite[/cyan]",
        border_style="magenta"
    ))

def run_debug_monitor():
    """Run the terminal dashboard."""
    console.print("[green]Starting Debug Monitor...[/green]")
    try:
        # Use the CLI dashboard logic
        dash = cli_dashboard.Dashboard(interval=2.0)
        dash.run()
    except KeyboardInterrupt:
        console.print("\n[yellow]Monitor stopped.[/yellow]")
    except Exception as e:
        console.print(f"[red]Error running monitor: {e}[/red]")

def run_antigravity_proxy():
    """Run the Windsurf Proxy."""
    console.print("[green]Starting Antigravity (Windsurf) Proxy...[/green]")
    port = int(Prompt.ask("Enter proxy port", default="9999"))
    
    try:
        # We need an instance of HighGravityAPI
        from highgravity_api import HighGravityAPI
        api = HighGravityAPI(auto_discover=True)
        if not api.connect():
            console.print("[red]Failed to connect to Antigravity. Is it running?[/red]")
            if not Confirm.ask("Continue anyway?", default=False):
                return

        proxy = setup_windsurf_proxy(api, port=port)
        console.print(f"[bold green]Proxy running at http://localhost:{port}[/bold green]")
        console.print("Press Ctrl+C to stop.")
        
        # Keep main thread alive
        import time
        while True:
            time.sleep(1)
            
    except KeyboardInterrupt:
        console.print("\n[yellow]Proxy stopped.[/yellow]")
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")

def run_direct_backend():
    """Run Direct Backend Test/Proxy."""
    console.print("[green]Direct Backend Mode[/green]")
    
    # Simple menu for direct backend actions
    action = Prompt.ask(
        "Choose action", 
        choices=["test", "proxy", "back"], 
        default="test"
    )
    
    if action == "back":
        return

    if action == "test":
        try:
            client = DirectBackendClient()
            console.print("Connecting to daily-cloudcode-pa.googleapis.com...")
            if client.connect():
                console.print("[green]Connected successfully![/green]")
                
                # Try to get token from environment or ask
                token = os.environ.get("GOOGLE_OAUTH_TOKEN")
                if not token:
                    console.print("[yellow]No token found in environment.[/yellow]")
                    token = Prompt.ask("Enter OAuth token (optional)")
                
                if token:
                    console.print("Testing GetUserStatus...")
                    resp = client.get_user_status(token)
                    console.print(f"Status: {resp.status}")
                    console.print(f"Message: {resp.message}")
                    if resp.headers:
                        console.print("Headers:")
                        for k, v in resp.headers.items():
                            console.print(f"  {k}: {v}")
            else:
                console.print("[red]Failed to connect.[/red]")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")

    elif action == "proxy":
        console.print("[yellow]Direct Proxy not yet implemented in CLI. Use 'Antigravity Proxy' instead.[/yellow]")

def main():
    while True:
        console.clear()
        show_header()
        
        table = Table(show_header=False, box=None)
        table.add_column("Option", style="cyan")
        table.add_column("Description")
        
        table.add_row("1", "Debug Monitor (Terminal)")
        table.add_row("2", "Antigravity Proxy (Windsurf)")
        table.add_row("3", "Direct Backend Tools")
        table.add_row("4", "Exit")
        
        console.print(table)
        
        choice = Prompt.ask("Select an option", choices=["1", "2", "3", "4"], default="1")
        
        if choice == "1":
            run_debug_monitor()
        elif choice == "2":
            run_antigravity_proxy()
        elif choice == "3":
            run_direct_backend()
        elif choice == "4":
            console.print("[bold]Goodbye![/bold]")
            sys.exit(0)
        
        Prompt.ask("\nPress Enter to continue...")

if __name__ == "__main__":
    main()
