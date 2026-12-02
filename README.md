# LAN Chess

A two-player chess game for Windows, built with Python and Tkinter.

## Windows release

Download `LANChess-Setup.exe` from the [1.0 release](https://github.com/Qubit-007/lan-chess-python/releases/tag/v1.0) and run it. The installer adds Start menu and optional desktop shortcuts, registers `lan-chess://` invite links, and can launch the game after setup. `LANChess.exe` is also available as a portable build; it opens the game directly but does not register invite links.

## Invite a friend

1. Choose **Host Game (White)** and the port to use (5050 by default).
2. Choose **Copy Invite Link** and enter an address your opponent can reach. Use your local IP address for a game on the same network.
3. For internet play, configure your router to forward the selected TCP port to the computer hosting the game, then share your public IP address or hostname. Allow the game through the host computer's firewall if prompted.
4. The other player must install LAN Chess and open the shared `lan-chess://` link. The app starts and connects to the host automatically.

Invite links connect directly to the host; they do not use a relay service. Router and firewall setup may be required for internet games.

## Run from source

```bash
python lan_chess.py
```
