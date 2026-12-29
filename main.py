import os, io, json, time, requests, asyncio
from concurrent.futures import ThreadPoolExecutor
import edge_tts
from gtts import gTTS
from PIL import Image
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

user_topic = os.environ.get("USER_PROMPT", "Ek chalaak bandar aur lalchi magarmach ki funny kahani")
print("🎬 Topic mila hai:", user_topic, flush=True)

# 1. Gemini se 10 Scenes wali Funny Hindi Cartoon Story banwana
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
prompt = f"""
Create a hilarious, detailed 10-scene funny cartoon story in simple, lively Hindi (written in Hindi Devanagari script) based on this idea: "{user_topic}".
Target length: 2.5 to 3.5 minutes of narration.
Make each scene's narration 3 to 4 expressive, comedic sentences with funny reactions and dialogues so the story feels complete and engaging!
Keep character appearances consistent across all image_prompts.
Return strictly valid JSON in this exact format:
{{
  "title": "Catchy Funny Hindi Cartoon Title",
  "description": "Funny Hindi Cartoon Story: {user_topic} #funnycartoon #hindistories #cartoon #moralstories",
  "scenes": [
    {{
      "narration": "Scene 1 detailed funny Hindi voiceover (3-4 sentences)",
      "image_prompt": "3D Pixar Disney style funny exaggerated cartoon scene, vibrant colors, expressive comedic characters, ..."
    }}
  ]
}}
"""

response = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
clean_json = response.text.replace("```json", "").replace("```", "").strip()
data = json.loads(clean_json)
scenes = data["scenes"]
print(f"📝 Kul {len(scenes)} scenes taiyar hue hain.", flush=True)

# 2. Fast Parallel Image Downloader (3 images ek sath download hongi)
def fetch_single_image(args):
    idx, prompt_text = args
    save_path = f"scene_{idx}.jpg"
    short_prompt = prompt_text[:180] + ", 3d pixar cartoon style, vibrant"
    encoded = requests.utils.quote(short_prompt)
    headers = {"User-Agent": "Mozilla/5.0"}

    for attempt in range(4):
        try:
            seed = idx * 100 + attempt
            # 'turbo' model aur 1024x576 size 4x zyada tez image banata hai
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

    # Backup visual agar server busy ho
    colors = [(52, 152, 219), (46, 204, 113), (155, 89, 182), (230, 126, 34), (231, 76, 60)]
    bg = Image.new("RGB", (1280, 720), color=colors[idx % len(colors)])
    bg.save(save_path, format="JPEG", quality=85)
    print(f"   🎨 Scene {idx+1} backup image set.", flush=True)
    return save_path

print("🚀 Saari 10 images parallel (tez) download ho rahi hain...", flush=True)
tasks = [(i, s["image_prompt"]) for i, s in enumerate(scenes)]
with ThreadPoolExecutor(max_workers=3) as executor:
    image_paths = list(executor.map(fetch_single_image, tasks))

# 3. Fast Voiceover Function (Edge-TTS + Google gTTS Fallback)
async def try_edge_tts(text, filename, voice):
    communicate = edge_tts.Communicate(text, voice, rate="+3%", max_retries=1, retry_delay=1.0)
    await communicate.save(filename)

def generate_voice_safe(text, filename):
    for v in ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"]:
        try:
            asyncio.run(try_edge_tts(text, filename, v))
            if os.path.exists(filename) and os.path.getsize(filename) > 1000:
                return
        except Exception:
            pass
    tts = gTTS(text=text, lang="hi", slow=False)
    tts.save(filename)

print("🎙️ Hindi voiceovers ban rahe hain...", flush=True)
clips = []
for i, scene in enumerate(scenes):
    img_path = image_paths[i]
    aud_path = f"scene_{i}.mp3"
    generate_voice_safe(scene["narration"], aud_path)
    
    audio = AudioFileClip(aud_path)
    duration = audio.duration + 0.35
    
    if i % 2 == 0:
        clip = (
            ImageClip(img_path)
            .set_duration(duration)
            .resize(lambda t: 1 + 0.025 * t)
            .set_position(("center", "center"))
            .set_audio(audio)
        )
    else:
        clip = (
            ImageClip(img_path)
            .set_duration(duration)
            .resize(lambda t: 1.15 - 0.02 * t)
            .set_position(("center", "center"))
            .set_audio(audio)
        )
    clips.append(clip)

# 4. Fast Render karna
print("🎞️ Video render ho rahi hai...", flush=True)
final_video = concatenate_videoclips(clips, method="compose")
final_video.write_videofile(
    "output.mp4",
    fps=24,
    codec="libx264",
    audio_codec="aac",
    preset="ultrafast",
    threads=4
)

# 5. Direct YouTube par Upload karna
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
            "categoryId": "23"
        },
        "status": {
            "privacyStatus": "private"
        }
    },
    media_body=MediaFileUpload("output.mp4", chunksize=-1, resumable=True)
)
yt_response = request.execute()
print("✅ Video YouTube par upload ho gayi! Video ID:", yt_response.get("id"), flush=True)
