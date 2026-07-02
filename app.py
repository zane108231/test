from flask import Flask, render_template, request, Response, jsonify
import requests
import uuid
import time
import json
import random
import re
from pathlib import Path
from bs4 import BeautifulSoup

app = Flask(__name__)

NGL_MESSAGES_FILE = Path(__file__).parent / 'ngl_messages.txt'
SRC_MESSAGES_DIR = Path(__file__).parent / 'src'
_messages_cache = None

SHORT_STANDALONE = {
    'hey', 'hii', 'hi', 'hello', 'yo', 'sup',
}


def split_compound_chunk(text):
    """Peel short greetings off the front, keep the rest as one message."""
    text = text.strip()
    if not text:
        return []

    words = text.split()
    if len(words) <= 2:
        return [text]

    parts = []
    rest = words[:]

    while rest:
        clean = re.sub(r'[^\w]', '', rest[0].lower())
        if clean in SHORT_STANDALONE:
            parts.append(rest.pop(0))
        else:
            break

    if rest:
        parts.append(' '.join(rest))

    return parts if len(parts) > 1 else [text]


def parse_message_file(raw):
    """Parse ngl_messages.txt into individual sendable messages."""
    if not raw.strip():
        return []

    messages = []
    normalized = ' '.join(raw.split())

    for chunk in normalized.split('?'):
        chunk = chunk.strip()
        if not chunk:
            continue
        for piece in split_compound_chunk(chunk):
            piece = piece.strip()
            if not piece:
                continue
            clean = re.sub(r'[^\w]', '', piece.lower())
            if piece.endswith('?') or clean in SHORT_STANDALONE:
                messages.append(piece)
            else:
                messages.append(piece + '?')

    if not raw.rstrip().endswith('?') and messages:
        last = messages[-1].rstrip('?')
        messages[-1] = last

    return messages


def load_src_messages():
    """Load one-per-line messages from src/*.txt for a bigger random pool."""
    if not SRC_MESSAGES_DIR.exists():
        return []

    extras = []
    for txt_file in sorted(SRC_MESSAGES_DIR.glob('*.txt')):
        try:
            for line in txt_file.read_text(encoding='utf-8').splitlines():
                line = line.strip()
                if line and not line.startswith('#'):
                    extras.append(line)
        except OSError:
            continue
    return extras


def dedupe_messages(messages):
    seen = set()
    unique = []
    for message in messages:
        key = message.lower().strip()
        if key not in seen:
            seen.add(key)
            unique.append(message)
    return unique


def load_ngl_messages():
    """Load and merge all message sources (cached)."""
    global _messages_cache
    if _messages_cache is not None:
        return _messages_cache

    parsed = []
    if NGL_MESSAGES_FILE.exists():
        parsed.extend(parse_message_file(NGL_MESSAGES_FILE.read_text(encoding='utf-8')))

    parsed.extend(load_src_messages())
    _messages_cache = dedupe_messages(parsed)
    return _messages_cache


class MessageDeck:
    """Shuffle without replacement — no repeat until every message has been used."""

    def __init__(self, messages):
        self.all_messages = list(messages)
        self.deck = []
        self.cycle = 1
        self._reshuffle()

    def _reshuffle(self):
        self.deck = self.all_messages.copy()
        random.shuffle(self.deck)

    def draw(self):
        if not self.deck:
            self.cycle += 1
            self._reshuffle()
        return self.deck.pop()

    @property
    def pool_size(self):
        return len(self.all_messages)

    @property
    def remaining_in_cycle(self):
        return len(self.deck)


# Privacy: rotate browser fingerprints so NGL cannot tie sends to one device.
MOBILE_USER_AGENTS = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; SM-S911B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 12; SAMSUNG SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/23.0 Chrome/115.0.0.0 Mobile Safari/537.36",
]

DESKTOP_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
]

ACCEPT_LANGUAGES = [
    "en-US,en;q=0.9",
    "en-PH,en;q=0.9",
    "en-US,en;q=0.8,fil;q=0.6",
]


def generate_device_id():
    """Fresh random ID per message — not tied to your real phone."""
    device_id = uuid.uuid4().hex
    return "-".join([device_id[i:i+8] for i in range(0, 32, 8)])


def build_privacy_headers(username, mobile_bias=True):
    """Build headers that mimic a generic browser session, not your real device."""
    pool = MOBILE_USER_AGENTS if mobile_bias else MOBILE_USER_AGENTS + DESKTOP_USER_AGENTS
    user_agent = random.choice(pool)

    return {
        "User-Agent": user_agent,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": random.choice(ACCEPT_LANGUAGES),
        "Accept-Encoding": "gzip, deflate, br",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Origin": "https://ngl.link",
        "Referer": f"https://ngl.link/{username}",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }


def build_privacy_payload(username, question):
    """Only send fields NGL requires — no real device or carrier data."""
    return {
        "username": username,
        "question": question,
        "deviceId": generate_device_id(),
        "gameSlug": "",
        "referrer": "",
    }


def privacy_delay(base_seconds=1.0):
    """Random gap between sends so traffic does not look like one bot."""
    time.sleep(base_seconds + random.uniform(0.3, 1.2))

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/check-username', methods=['POST'])
def check_username():
    username = request.form.get('username')
    if not username:
        return jsonify({'error': 'Username is required'}), 400

    try:
        profile_url = f"https://ngl.link/{username}"
        headers = build_privacy_headers(username)
        response = requests.get(profile_url, headers=headers)

        if response.status_code == 404:
            return jsonify({'error': 'User not found'}), 404

        if response.status_code != 200:
            return jsonify({'error': f'Failed to fetch profile (Status: {response.status_code})'}), 400

        soup = BeautifulSoup(response.text, 'html.parser')
        pfp_element = soup.find('img', {'class': 'profile-picture'})
        pfp_url = pfp_element['src'] if pfp_element else None
        display_name_element = soup.find('h1', {'class': 'display-name'})
        display_name = display_name_element.text.strip() if display_name_element else username
        bio_element = soup.find('p', {'class': 'bio'})
        bio = bio_element.text.strip() if bio_element else None

        return jsonify({
            'exists': True,
            'username': username,
            'display_name': display_name,
            'pfp_url': pfp_url,
            'bio': bio,
            'profile_url': profile_url
        })

    except Exception as e:
        return jsonify({'error': f'Error checking username: {str(e)}'}), 500


@app.route('/ngl-messages-info')
def ngl_messages_info():
    messages = load_ngl_messages()
    if not messages:
        return jsonify({'error': 'No messages found in ngl_messages.txt'}), 404
    return jsonify({
        'count': len(messages),
        'sample': random.sample(messages, min(5, len(messages))),
        'no_repeat': True,
        'note': 'Each job shuffles all messages — none repeat until the full list is used.'
    })


def send_single_message(username, question):
    headers = build_privacy_headers(username)
    payload = build_privacy_payload(username, question)
    response = requests.post("https://ngl.link/api/submit", headers=headers, data=payload)
    return response.status_code == 200


@app.route('/send-stream')
def send_stream():
    username = request.args.get('username')
    question = request.args.get('question', '')
    count = request.args.get('count', type=int)
    duration = request.args.get('duration', type=int)
    use_random = request.args.get('random', 'false').lower() == 'true'

    if not username:
        return jsonify({'error': 'Username is required'}), 400

    if use_random:
        messages_pool = load_ngl_messages()
        if not messages_pool:
            return jsonify({'error': 'ngl_messages.txt is empty or missing'}), 400
    else:
        messages_pool = None
        if not question.strip():
            return jsonify({'error': 'Message is required'}), 400

    if not duration and not count:
        return jsonify({'error': 'Provide either count or duration'}), 400

    if duration and duration < 1:
        return jsonify({'error': 'Duration must be at least 1 second'}), 400

    if count and count < 1:
        return jsonify({'error': 'Count must be at least 1'}), 400

    def generate():
        success_count = 0
        i = 0
        start_time = time.time()
        deck = MessageDeck(messages_pool) if use_random else None

        while True:
            if duration:
                if time.time() - start_time >= duration:
                    break
            else:
                if i >= count:
                    break

            i += 1
            message_text = deck.draw() if use_random else question

            try:
                if send_single_message(username, message_text):
                    success_count += 1
                    status = "success"
                    message = None
                else:
                    status = "error"
                    message = f"Failed to send message {i} (Status: error)"

            except Exception as e:
                status = "error"
                message = f"Error sending message {i}: {str(e)}"

            if duration:
                elapsed = time.time() - start_time
                progress_total = duration
                progress_count = min(int(elapsed), duration)
            else:
                progress_total = count
                progress_count = i

            data = {
                'type': 'progress',
                'count': progress_count,
                'total': progress_total,
                'sent': i,
                'status': status,
                'success': success_count,
                'mode': 'duration' if duration else 'count'
            }

            if use_random and message_text:
                data['message_text'] = message_text
                data['remaining_unique'] = deck.remaining_in_cycle
                data['pool_size'] = deck.pool_size
                if deck.cycle > 1:
                    data['cycle'] = deck.cycle

            if message:
                data['message'] = message

            yield f"data: {json.dumps(data)}\n\n"
            privacy_delay(1.0)

        completion_data = {
            'type': 'complete',
            'success': success_count,
            'total': i,
            'mode': 'duration' if duration else 'count'
        }
        yield f"data: {json.dumps(completion_data)}\n\n"

    return Response(generate(), mimetype='text/event-stream')

# ✅ NEW endpoint for Telegram bot usage
@app.route('/bomb-ngl', methods=['POST'])
def bomb_ngl():
    data = request.json
    username = data.get('username')
    question = data.get('question', "This is an anonymous message!")
    count = int(data.get('count', 1))

    if not username:
        return jsonify({"error": "Missing username"}), 400

    success_count = 0

    for i in range(count):
        headers = build_privacy_headers(username)
        payload = build_privacy_payload(username, question)

        try:
            res = requests.post("https://ngl.link/api/submit", headers=headers, data=payload)
            if res.status_code == 200:
                success_count += 1
        except Exception:
            pass

        privacy_delay(1.0)

    return jsonify({"status": "success", "messages_sent": success_count})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000, debug=False)
