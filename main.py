import os, io, json, time, math, requests, asyncio
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import scipy.io.wavfile as wavfile
import edge_tts
from gtts import gTTS
from PIL import Image
import torch
from transformers import AutoProcessor, MusicgenForConditionalGeneration
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips, concatenate_audioclips
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

song_prompt = os.environ.get("SONG_PROMPT", "Chintu saanp aur gorilla ka nonstop Punjabi DJ dhol remix song")
print("🎧 DJ Remix Topic:", song_prompt, flush=True)

# 1. Gemini se Lyrics banwana (Auto-Fallback Models ke sath)
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
prompt = f"""
Create a super energetic, hyped-up 8-stanza Punjabi/Hindi DJ Remix party song (written in Hindi Devanagari script so TTS pronounces Punjabi/Hindi clearly) based on: "{song_prompt}".
Include catchy DJ shoutouts (like 'DJ wale babu!', 'Balle balle!', 'Drop the beat!', 'Nacho saare!'), heavy rhythm, and a repeating viral hook chorus!
Also provide an English music prompt for AI heavy bass DJ remix beat generation.
Return strictly valid JSON in this exact format:
{{
  "title": "Catchy DJ Remix Song Title | Nonstop Bass Boosted 3D Cartoon DJ Mix",
  "description": "Full Bass Boosted AI DJ Remix Song: {song_prompt} #djremix #punjabidjsong #bassboosted #cartoondj #partyremix",
  "music_style": "heavy bass boosted Punjabi dhol EDM DJ remix club dance beat, 130 bpm, punchy kick drum, energetic synth drop",
  "stanzas": [
    {{
      "lyrics": "4 short high-energy rhyming DJ party lines in Hindi Devanagari",
      "image_prompt": "3D Pixar style funny cartoon animals wearing headphones at a glowing neon DJ booth with laser lights and dancing crowd, vibrant party, 4k"
    }}
  ]
}}
"""

def generate_with_fallback(prompt_text):
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-2.5-flash-lite"]
    for attempt in range(3):
        for model_name in models_to_try:
            try:
                print(f"🤖 Model try ho raha hai: {model_name}...", flush=True)
                res = client.models.generate_content(model=model_name, contents=prompt_text)
                if res and res.text:
                    return res.text
            except Exception as e:
                print(f"⚠️ {model_name} busy hai ({e}), agla model try kar rahe hain...", flush=True)
                time.sleep(3)
    raise RuntimeError("Saare Gemini models abhi busy hain, 2 minute baad dubara chalayein.")

raw_text = generate_with_fallback(prompt)
clean_json = raw_text.replace("```json", "").replace("```", "").strip()
data = json.loads(clean_json)
stanzas = data["stanzas"]
print(f"🔥 Kul {len(stanzas)} DJ Remix stanzas taiyar hain!", flush=True)

# 2. Heavy Bass DJ Remix Beat Generate Karna (Direct Model + Processor Fix)
print("🎛️ Heavy Bass DJ Remix beat compose ho rahi hai (2-3 min lagenge)...", flush=True)
try:
    processor = AutoProcessor.from_pretrained("facebook/musicgen-small")
    model = MusicgenForConditionalGeneration.from_pretrained("facebook/musicgen-small")
    inputs = processor(text=[data["music_style"]], padding=True, return_tensors="pt")
    with torch.no_grad():
        audio_values = model.generate(**inputs, max_new_tokens=600)
    sampling_rate = model.config.audio_encoder.sampling_rate
    audio_data = audio_values[0, 0].cpu().numpy()
    audio_norm = np.int16(audio_data / np.max(np.abs(audio_data)) * 16000)
    wavfile.write("dj_beat_loop.wav", sampling_rate, audio_norm)
    print("✅ AI DJ Remix Beat taiyar ho gayi!", flush=True)
except Exception as e:
    print(f"⚠️ MusicGen fallback ({e}), punchy electronic DJ beat banayi ja rahi hai...", flush=True)
    sr = 22050
    t = np.linspace(0, 8, sr * 8, endpoint=False)
    beat_pos = (t * 2.16) % 1.0 # 130 BPM kick + synth
    kick = np.sin(2 * np.pi * (120 * np.exp(-15 * beat_pos) + 45) * t) * np.exp(-6 * beat_pos)
    synth = 0.25 * np.sin(2 * np.pi * 220 * t) * ((t * 4.32) % 1.0 < 0.5)
    mix = kick + synth
    audio_norm = np.int16(mix / np.max(np.abs(mix)) * 16000)
    wavfile.write("dj_beat_loop.wav", sr, audio_norm)

# 3. Neon 3D Cartoon Party Visuals Parallel Download Karna
def fetch_single_image(args):
    idx, prompt_text = args
    save_path = f"dj_scene_{idx}.jpg"
    short_prompt = prompt_text[:185] + ", 3d pixar cartoon neon DJ party, laser lights, vibrant"
    encoded = requests.utils.quote(short_prompt)
    headers = {"User-Agent": "Mozilla/5.0"}

    for attempt in range(4):
        try:
            seed = idx * 140 + attempt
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
                print(f"   ⚡ DJ Scene {idx+1} image ready!", flush=True)
                return save_path
        except Exception:
            pass
        time.sleep(2 + attempt)

    colors = [(138, 43, 226), (255, 20, 147), (0, 191, 255), (255, 69, 0)]
    bg = Image.new("RGB", (1280, 720), color=colors[idx % len(colors)])
    bg.save(save_path, format="JPEG", quality=85)
    return save_path

print("🚀 Neon DJ Party visuals download ho rahe hain...", flush=True)
tasks = [(i, s["image_prompt"]) for i, s in enumerate(stanzas)]
with ThreadPoolExecutor(max_workers=3) as executor:
    image_paths = list(executor.map(fetch_single_image, tasks))

# 4. Energetic DJ Vocals + Echo Effect Banana
async def try_edge_tts(text, filename, voice):
    communicate = edge_tts.Communicate(text, voice, rate="+16%", pitch="+8Hz", max_retries=1, retry_delay=1.0)
    await communicate.save(filename)

def generate_dj_vocal(text, filename):
    for v in ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"]:
        try:
            asyncio.run(try_edge_tts(text, filename, v))
            if os.path.exists(filename) and os.path.getsize(filename) > 1000:
                return
        except Exception:
            pass
    tts = gTTS(text=text, lang="hi", slow=False)
    tts.save(filename)

print("🎤 DJ Vocals aur Echo effect mix ho rahe hain...", flush=True)
clips = []
for i, stanza in enumerate(stanzas):
    img_path = image_paths[i]
    voc_path = f"dj_vocal_{i}.mp3"
    generate_dj_vocal(stanza["lyrics"], voc_path)
    
    main_vocal = AudioFileClip(voc_path)
    echo_vocal = main_vocal.set_start(0.22).volumex(0.32)
    dj_voice_mix = CompositeAudioClip([main_vocal, echo_vocal])
    
    duration = main_vocal.duration + 0.5
    
    if i % 2 == 0:
        clip = (
            ImageClip(img_path)
            .set_duration(duration)
            .resize(lambda t: 1 + 0.045 * t)
            .set_position(("center", "center"))
            .set_audio(dj_voice_mix)
        )
    else:
        clip = (
            ImageClip(img_path)
            .set_duration(duration)
            .resize(lambda t: 1.18 - 0.035 * t)
            .set_position(("center", "center"))
            .set_audio(dj_voice_mix)
        )
    clips.append(clip)

# 5. DJ Beat ko High Volume ke sath Sync karke Final Video Render Karna
raw_video = concatenate_videoclips(clips, method="compose")
total_vid_dur = raw_video.duration

base_beat = AudioFileClip("dj_beat_loop.wav")
repeats = int(total_vid_dur // base_beat.duration) + 2
looped_beat = concatenate_audioclips([base_beat] * repeats).subclip(0, total_vid_dur).volumex(0.65)

final_audio = CompositeAudioClip([raw_video.audio, looped_beat])
final_video = raw_video.set_audio(final_audio)

print("🎞️ DJ Remix Video render ho rahi hai...", flush=True)
final_video.write_videofile(
    "dj_remix_video.mp4",
    fps=24,
    codec="libx264",
    audio_codec="aac",
    preset="ultrafast",
    threads=4
)

# 6. Direct YouTube par Upload karna
print("📤 YouTube par DJ Remix upload ho rahi hai...", flush=True)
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
            "categoryId": "10"
        },
        "status": {
            "privacyStatus": "private"
        }
    },
    media_body=MediaFileUpload("dj_remix_video.mp4", chunksize=-1, resumable=True)
)
yt_response = request.execute()
print("✅ DJ Remix Video YouTube par upload ho gayi! Video ID:", yt_response.get("id"), flush=True)
