import os, io, json, time, requests, asyncio
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import scipy.io.wavfile as wavfile
import edge_tts
from gtts import gTTS
from PIL import Image
from transformers import pipeline
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips, concatenate_audioclips
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

song_prompt = os.environ.get("SONG_PROMPT", "Chintu green saanp aur gorilla ka funny bhangra song")
print("🎶 Gaane ka topic:", song_prompt, flush=True)

# 1. Gemini se Gaane ke Lyrics, Music Style aur Cartoon Scenes banwana
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
prompt = f"""
Create a super catchy, rhythmic 8-stanza funny song in lively Punjabi/Hindi (written in Hindi Devanagari script so TTS pronounces it clearly) based on: "{song_prompt}".
Include a repeating energetic chorus and fun rhyming verses!
Also provide an English music prompt for AI background music generation (e.g., "upbeat energetic Punjabi dhol bhangra cartoon dance beat, 120 bpm, catchy melody").
Return strictly valid JSON in this exact format:
{{
  "title": "Catchy Song Title | Funny 3D Cartoon Song",
  "description": "Original AI Cartoon Song: {song_prompt} #aisong #punjabisong #funnycartoon #hindisong",
  "music_style": "upbeat energetic Punjabi dhol bhangra funny cartoon dance beat, lively rhythm",
  "stanzas": [
    {{
      "lyrics": "4 short rhythmic rhyming lines in Hindi Devanagari",
      "image_prompt": "3D Pixar Disney style funny cartoon character dancing happily, vibrant party lighting, 4k"
    }}
  ]
}}
"""

response = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
clean_json = response.text.replace("```json", "").replace("```", "").strip()
data = json.loads(clean_json)
stanzas = data["stanzas"]
print(f"📝 Kul {len(stanzas)} stanzas aur music style taiyar: {data['music_style']}", flush=True)

# 2. AI Background Music Track Generate Karna (Meta MusicGen Small - Free Open Source)
print("🎹 AI Background Music compose ho raha hai (2-3 min lagenge)...", flush=True)
synthesizer = pipeline("text-to-audio", model="facebook/musicgen-small", device=-1)
music_out = synthesizer(data["music_style"], forward_params={"do_sample": True, "max_new_tokens": 750})
audio_data = music_out["audio"][0]
sampling_rate = music_out["sampling_rate"]
# Volume thora balance karna taake vocals saaf sunai dein
audio_norm = np.int16(audio_data / np.max(np.abs(audio_data)) * 12000)
wavfile.write("ai_music_loop.wav", sampling_rate, audio_norm)
print("✅ AI Music track ban gaya!", flush=True)

# 3. Cartoon Images Parallel Download Karna
def fetch_single_image(args):
    idx, prompt_text = args
    save_path = f"song_scene_{idx}.jpg"
    short_prompt = prompt_text[:185] + ", 3d pixar cartoon animation, colorful, joyful"
    encoded = requests.utils.quote(short_prompt)
    headers = {"User-Agent": "Mozilla/5.0"}

    for attempt in range(4):
        try:
            seed = idx * 120 + attempt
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
                print(f"   ⚡ Scene {idx+1} image ready!", flush=True)
                return save_path
        except Exception:
            pass
        time.sleep(2 + attempt)

    colors = [(255, 111, 97), (107, 91, 149), (136, 176, 75), (240, 98, 146)]
    bg = Image.new("RGB", (1280, 720), color=colors[idx % len(colors)])
    bg.save(save_path, format="JPEG", quality=85)
    return save_path

print("🚀 Cartoon dance visuals download ho rahe hain...", flush=True)
tasks = [(i, s["image_prompt"]) for i, s in enumerate(stanzas)]
with ThreadPoolExecutor(max_workers=3) as executor:
    image_paths = list(executor.map(fetch_single_image, tasks))

# 4. Har Stanza ke Vocals aur Video Clips Banana
async def try_edge_tts(text, filename, voice):
    communicate = edge_tts.Communicate(text, voice, rate="+12%", pitch="+6Hz", max_retries=1, retry_delay=1.0)
    await communicate.save(filename)

def generate_vocal(text, filename):
    for v in ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"]:
        try:
            asyncio.run(try_edge_tts(text, filename, v))
            if os.path.exists(filename) and os.path.getsize(filename) > 1000:
                return
        except Exception:
            pass
    tts = gTTS(text=text, lang="hi", slow=False)
    tts.save(filename)

print("🎤 Vocals aur scenes sync ho rahe hain...", flush=True)
clips = []
for i, stanza in enumerate(stanzas):
    img_path = image_paths[i]
    voc_path = f"vocal_{i}.mp3"
    generate_vocal(stanza["lyrics"], voc_path)
    
    vocal_audio = AudioFileClip(voc_path)
    duration = vocal_audio.duration + 0.4
    
    if i % 2 == 0:
        clip = (
            ImageClip(img_path)
            .set_duration(duration)
            .resize(lambda t: 1 + 0.03 * t)
            .set_position(("center", "center"))
            .set_audio(vocal_audio)
        )
    else:
        clip = (
            ImageClip(img_path)
            .set_duration(duration)
            .resize(lambda t: 1.15 - 0.025 * t)
            .set_position(("center", "center"))
            .set_audio(vocal_audio)
        )
    clips.append(clip)

# 5. AI Music ko Poori Video ki Length tak Loop karke Mix Karna
raw_video = concatenate_videoclips(clips, method="compose")
total_vid_dur = raw_video.duration

base_music = AudioFileClip("ai_music_loop.wav")
repeats = int(total_vid_dur // base_music.duration) + 2
looped_music = concatenate_audioclips([base_music] * repeats).subclip(0, total_vid_dur).volumex(0.45)

final_audio = CompositeAudioClip([raw_video.audio, looped_music])
final_video = raw_video.set_audio(final_audio)

print("🎞️ Final AI Song Video render ho rahi hai...", flush=True)
final_video.write_videofile(
    "final_song.mp4",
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
            "categoryId": "10" # Music
        },
        "status": {
            "privacyStatus": "private"
        }
    },
    media_body=MediaFileUpload("final_song.mp4", chunksize=-1, resumable=True)
)
yt_response = request.execute()
print("✅ AI Song Video YouTube par upload ho gayi! Video ID:", yt_response.get("id"), flush=True)
