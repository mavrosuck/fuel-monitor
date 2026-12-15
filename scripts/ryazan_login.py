"""Authorize a personal Telegram session and upload it directly to GitHub."""
import base64
import getpass
import os
import subprocess
import tempfile
from pathlib import Path

from telethon.sync import TelegramClient


def main() -> None:
    os.umask(0o077)
    api_id = int(input('Telegram API ID: ').strip())
    api_hash = getpass.getpass('Telegram API hash: ').strip()
    phone = getpass.getpass('Your phone (+country code): ').strip()
    with tempfile.TemporaryDirectory(prefix='ryazan-login-') as directory:
        session_path = Path(directory) / 'ryazan.session'
        client = TelegramClient(str(session_path), api_id, api_hash)
        client.connect()
        try:
            if not client.is_user_authorized():
                client.send_code_request(phone)
                from telethon.errors import SessionPasswordNeededError
                try:
                    client.sign_in(phone, input('Telegram code: ').strip())
                except SessionPasswordNeededError:
                    client.sign_in(password=getpass.getpass('Two-factor password: '))
            client.get_entity('RyazanDrivers')
        finally:
            client.disconnect()
        encoded = base64.b64encode(session_path.read_bytes())
        subprocess.run(['gh', 'secret', 'set', 'TELETHON_SESSION_RYAZAN_B64', '--repo', 'mavrosuck/fuel-monitor'], input=encoded, check=True)
    print('Ryazan session saved to GitHub. Temporary local session removed.')


if __name__ == '__main__':
    main()
