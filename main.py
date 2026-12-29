import os, io, json, time, requests, asyncio
import edge_tts
from gtts import gTTS
from PIL import Image, ImageDraw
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
print(f"📝 Kul {len(data['scenes'])} scenes taiyar hue hain.", flush=True)

# 2. Voiceover Function (Edge-TTS + Google gTTS Automatic Fallback)
async def try_edge_tts(text, filename, voice):
    communicate = edge_tts.Communicate(text, voice, rate="+3%", max_retries=2, retry_delay=2.0)
    await communicate.save(filename)

def generate_voice_safe(text, filename):
    voices = ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural", "ur-PK-AsadNeural"]
    for v in voices:
        try:
            asyncio.run(try_edge_tts(text, filename, v))
            if os.path.exists(filename) and os.path.getsize(filename) > 1000:
                return
        except Exception:
            time.sleep(1.5)
    # Agar Microsoft IP block kare to Google TTS (100% reliable)
    print("   🔊 Google TTS backup voice istemal ho rahi hai...", flush=True)
    tts = gTTS(text=text, lang="hi", slow=False)
    tts.save(filename)

# 3. Image Downloader (Multi-model + Proper Rate-Limit Cooldown)
def download_valid_image(prompt_text, save_path, scene_num, retries=5):
    short_prompt = prompt_text[:200] + ", 3d pixar cartoon style, vibrant, 4k"
    encoded = requests.utils.quote(short_prompt)
    headers = {"User-Agent": "Mozilla/5.0"}
    models = ["flux", "turbo", "flux", "turbo", "flux"]

    for attempt in range(retries):
        try:
            seed = scene_num * 100 + attempt
            model_name = models[attempt % len(models)]
            url = "".join([
                "https://",
                "image.pollinations.ai/prompt/",
                encoded,
                f"?width=1280&height=720&seed={seed}&nologo=true&model={model_name}"
            ])
            r = requests.get(url, headers=headers, timeout=65)
            if r.status_code == 200 and len(r.content) > 5000:
                img = Image.open(io.BytesIO(r.content)).convert("RGB")
                img = img.resize((1280, 720))
                img.save(save_path, format="JPEG", quality=92)
                print(f"   ✅ Scene {scene_num+1} image download ho gayi ({model_name}).", flush=True)
                return True
        except Exception as e:
            print(f"   ⚠️ Scene {scene_num+1} attempt {attempt+1} wait kar raha hai...", flush=True)
        time.sleep(6) # Pollinations rate-limit se bachne ke liye 6 sec cooldown

    # Last resort backup
    colors = [(52, 152, 219), (46, 204, 113), (155, 89, 182), (230, 126, 34), (231, 76, 60)]
    bg = Image.new("RGB", (1280, 720), color=colors[scene_num % len(colors)])
    bg.save(save_path, format="JPEG", quality=90)
    return False

clips = []
for i, scene in enumerate(data["scenes"]):
    print(f"🎨 Scene {i+1}/{len(data['scenes'])} ban raha hai...", flush=True)
    img_path = f"scene_{i}.jpg"
    aud_path = f"scene_{i}.mp3"
    
    download_valid_image(scene["image_prompt"], img_path, i)
    generate_voice_safe(scene["narration"], aud_path)
    
    audio = AudioFileClip(aud_path)
    duration = audio.duration + 0.4
    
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
    time.sleep(5) # Har scene ke baad 5 second pause taake kisi API par limit na lage

# 4. Fast Render karna
print("🎞️ Mukammal video render ho rahi hai...", flush=True)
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
print("🚀 YouTube par upload shuru ho rahi hai...", flush=True)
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
print("✅ 2.5-3.5 Minute Hindi Funny Cartoon Video YouTube par upload ho gayi! Video ID:", yt_response.get("id"), flush=True)
