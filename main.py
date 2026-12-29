import os, io, json, time, math, wave, struct, requests, asyncio
from concurrent.futures import ThreadPoolExecutor
import edge_tts
from gtts import gTTS
from PIL import Image
from moviepy.editor import ImageClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

user_topic = os.environ.get("USER_PROMPT", "Chintu bandar aur mota haathi ki funny poem")
print("🎵 Rhyme Topic mila hai:", user_topic, flush=True)

# 1. Gemini se 10 Stanzas wali Funny Kids Rhyme / Poem banwana
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
prompt = f"""
Write a super catchy, hilarious, rhythmic 10-stanza kids poem / nursery rhyme in simple, playful Hindi (written in Hindi Devanagari script) about: "{user_topic}".
Make sure every stanza has fun rhyming lines (tuk-bandi), sound words (like 'dham-dham', 'chham-chham', 'ha-ha-ha'), and a repeating funny chorus!
Each stanza should be 4 short rhyming lines so the whole song is around 2 to 3 minutes long.
Return strictly valid JSON in this exact format:
{{
  "title": "Catchy Kids Funny Rhyme Title | Hindi Nursery Rhymes",
  "description": "Funny Kids Poem & Cartoon Song: {user_topic} #kidssong #hindirhymes #funnycartoon #nurseryrhymes",
  "scenes": [
    {{
      "lyrics": "4 short rhyming lines in Hindi Devanagari for stanza 1",
      "image_prompt": "3D Pixar Disney style cute colorful kids cartoon illustration, happy expressive animals dancing, bright sunny background, ..."
    }}
  ]
}}
"""

response = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
clean_json = response.text.replace("```json", "").replace("```", "").strip()
data = json.loads(clean_json)
scenes = data["scenes"]
print(f"📝 Kul {len(scenes)} stanzas taiyar hue hain.", flush=True)

# 2. Free Copyright-Free Cartoon Background Beat Generator (Pure Python)
def create_cartoon_beat(duration_sec, filename="bg_music.wav"):
    sample_rate = 22050
    num_samples = int(duration_sec * sample_rate)
    # Khushgawar C-Major kids xylophone melody notes (Hz)
    notes = [261.63, 329.63, 392.00, 523.25, 392.00, 329.63, 293.66, 392.00]
    beat_len = int(0.32 * sample_rate)

    with wave.open(filename, "w") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            note_idx = (i // beat_len) % len(notes)
            freq = notes[note_idx]
            pos_in_beat = (i % beat_len) / beat_len
            # Soft pluck envelope taake awaaz ke neeche halka sa music chale
            envelope = math.exp(-4.5 * pos_in_beat)
            val = 0.06 * envelope * math.sin(2 * math.pi * freq * (i / sample_rate))
            sample = int(max(-32767, min(32767, val * 32767)))
            frames.extend(struct.pack("<h", sample))
        wav_file.writeframes(frames)
    return filename

# 3. Fast Parallel Cartoon Image Downloader
def fetch_single_image(args):
    idx, prompt_text = args
    save_path = f"scene_{idx}.jpg"
    short_prompt = prompt_text[:180] + ", 3d pixar kids cartoon, cute, colorful, bright"
    encoded = requests.utils.quote(short_prompt)
    headers = {"User-Agent": "Mozilla/5.0"}

    for attempt in range(4):
        try:
            seed = idx * 100 + attempt
            url = "".join([
                "https://",
                "image.pollinations.ai/prompt/",
                encoded,
                f"?width=1024&height=576&seed={seed}&nologo=true&model=turbo"
            ])
            r = requests.get(url, headers=headers, timeout=35)
            if r.status_code == 200 and len(r.content) > 4000:
                img = Image.open(io.BytesIO(r.content)).convert("RGB")
                img = img.resize((1280, 720))
                img.save(save_path, format="JPEG", quality=90)
                print(f"   ⚡ Stanza {idx+1} image ready!", flush=True)
                return save_path
        except Exception:
            pass
        time.sleep(2 + attempt)

    colors = [(255, 183, 77), (129, 199, 132), (100, 181, 246), (240, 98, 146), (186, 104, 200)]
    bg = Image.new("RGB", (1280, 720), color=colors[idx % len(colors)])
    bg.save(save_path, format="JPEG", quality=85)
    return save_path

print("🚀 Cartoon images download ho rahi hain...", flush=True)
tasks = [(i, s["image_prompt"]) for i, s in enumerate(scenes)]
with ThreadPoolExecutor(max_workers=3) as executor:
    image_paths = list(executor.map(fetch_single_image, tasks))

# 4. Playful Kids Rhyme Voiceover (Edge-TTS + Google gTTS Fallback)
async def try_edge_tts(text, filename, voice):
    # Thori tez aur playful pitch ke sath rhyme parhna
    communicate = edge_tts.Communicate(text, voice, rate="+10%", pitch="+5Hz", max_retries=1, retry_delay=1.0)
    await communicate.save(filename)

def generate_rhyme_voice(text, filename):
    for v in ["hi-IN-SwaraNeural", "hi-IN-MadhurNeural"]:
        try:
            asyncio.run(try_edge_tts(text, filename, v))
            if os.path.exists(filename) and os.path.getsize(filename) > 1000:
                return
        except Exception:
            pass
    tts = gTTS(text=text, lang="hi", slow=False)
    tts.save(filename)

print("🎤 Kids rhyme voiceover ban raha hai...", flush=True)
clips = []
for i, scene in enumerate(scenes):
    img_path = image_paths[i]
    aud_path = f"stanza_{i}.mp3"
    generate_rhyme_voice(scene["lyrics"], aud_path)
    
    voice_audio = AudioFileClip(aud_path)
    duration = voice_audio.duration + 0.3
    
    # Har stanza ke liye halka cartoon xylophone music bana kar voice ke sath mix karna
    beat_path = create_cartoon_beat(duration, f"beat_{i}.wav")
    beat_audio = AudioFileClip(beat_path)
    mixed_audio = CompositeAudioClip([voice_audio, beat_audio])
    
    if i % 2 == 0:
        clip = (
            ImageClip(img_path)
            .set_duration(duration)
            .resize(lambda t: 1 + 0.03 * t)
            .set_position(("center", "center"))
            .set_audio(mixed_audio)
        )
    else:
        clip = (
            ImageClip(img_path)
            .set_duration(duration)
            .resize(lambda t: 1.15 - 0.025 * t)
            .set_position(("center", "center"))
            .set_audio(mixed_audio)
        )
    clips.append(clip)

# 5. Fast Render karna
print("🎞️ Kids Rhyme Video render ho rahi hai...", flush=True)
final_video = concatenate_videoclips(clips, method="compose")
final_video.write_videofile(
    "output.mp4",
    fps=24,
    codec="libx264",
    audio_codec="aac",
    preset="ultrafast",
    threads=4
)

# 6. Direct YouTube par Upload karna
print("📤 YouTube par upload shuru ho rahi hai...", flush=True)
token_endpoint = "".join(["https://", "oauth2.googleapis", ".com/token"])
creds = Credentials(
    None,
    refresh_token=os.environ["YT_REFRESH_TOKEN"],
    token_uri=token_endpoint,
    client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"]
)
youtube = build("youtube", "v3", credentials=creds)

request = youtube.videos().insert(
    part="snippet,status",
    body={
        "snippet": {
            "title": data["title"][:95],
            "description": data["description"],
            "categoryId": "10" # 10 = Music category
        },
        "status": {
            "privacyStatus": "private"
        }
    },
    media_body=MediaFileUpload("output.mp4", chunksize=-1, resumable=True)
)
yt_response = request.execute()
print("✅ Kids Funny Rhyme Video YouTube par upload ho gayi! Video ID:", yt_response.get("id"), flush=True)
