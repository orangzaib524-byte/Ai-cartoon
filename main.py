import os, io, json, time, requests, asyncio
import edge_tts
from PIL import Image, ImageDraw
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# Pillow 10+ aur MoviePy 1.0.3 compatibility fix
if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

user_topic = os.environ.get("USER_PROMPT", "Ek chalaak bandar aur lalchi magarmach ki funny kahani")
print("🎬 Topic mila hai:", user_topic)

# 1. Gemini se 12 Scenes wali Lambi Funny Hindi Cartoon Story banwana
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
prompt = f"""
Create a hilarious, detailed 12-scene funny cartoon story in simple, lively Hindi (written in Hindi Devanagari script) based on this idea: "{user_topic}".
Target length: 3 to 4 minutes of narration.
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
print(f"📝 Kul {len(data['scenes'])} scenes taiyar hue hain.")

# 2. Har scene ki Image (Verify + Retry ke sath) aur Hindi Voiceover banana
async def generate_voice(text, filename):
    communicate = edge_tts.Communicate(text, "hi-IN-MadhurNeural", rate="+3%")
    await communicate.save(filename)

def download_valid_image(prompt_text, save_path, scene_num, retries=4):
    # Prompt ko chota aur clean rakhna taake URL limit cross na ho
    short_prompt = prompt_text[:220] + ", 3d pixar cartoon style, vibrant, 4k"
    encoded = requests.utils.quote(short_prompt)
    headers = {"User-Agent": "Mozilla/5.0"}

    for attempt in range(retries):
        try:
            seed = scene_num * 100 + attempt
            url = "".join([
                "https://",
                "image.pollinations.ai/prompt/",
                encoded,
                f"?width=1280&height=720&seed={seed}&nologo=true&model=flux"
            ])
            r = requests.get(url, headers=headers, timeout=60)
            if r.status_code == 200 and len(r.content) > 5000:
                # Verify karna ke waqai valid image bytes hain (HTML page nahi)
                img = Image.open(io.BytesIO(r.content)).convert("RGB")
                img = img.resize((1280, 720))
                img.save(save_path, format="JPEG", quality=92)
                print(f"   ✅ Scene {scene_num+1} image download aur verify ho gayi.")
                return True
        except Exception as e:
            print(f"   ⚠️ Scene {scene_num+1} attempt {attempt+1} failed ({e}), dubara koshish...")
        time.sleep(4)

    # Agar Pollinations server down ho to valid JPEG fallback banana taake MoviePy crash na ho
    print(f"   🎨 Scene {scene_num+1} ke liye backup visual banaya ja raha hai...")
    colors = [(52, 152, 219), (46, 204, 113), (155, 89, 182), (230, 126, 34), (231, 76, 60)]
    bg = Image.new("RGB", (1280, 720), color=colors[scene_num % len(colors)])
    draw = ImageDraw.Draw(bg)
    draw.rectangle([40, 40, 1240, 680], outline=(255, 255, 255), width=8)
    bg.save(save_path, format="JPEG", quality=90)
    return False

clips = []
for i, scene in enumerate(data["scenes"]):
    print(f"🎨 Scene {i+1}/{len(data['scenes'])} ban raha hai...")
    img_path = f"scene_{i}.jpg"
    aud_path = f"scene_{i}.mp3"
    
    download_valid_image(scene["image_prompt"], img_path, i)
    asyncio.run(generate_voice(scene["narration"], aud_path))
    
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
    time.sleep(2)

# 3. Fast Render karna
print("🎞️ Mukammal video render ho rahi hai...")
final_video = concatenate_videoclips(clips, method="compose")
final_video.write_videofile(
    "output.mp4",
    fps=24,
    codec="libx264",
    audio_codec="aac",
    preset="ultrafast",
    threads=4
)

# 4. Direct YouTube par Upload karna
print("🚀 YouTube par upload shuru ho rahi hai...")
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
print("✅ 2-5 Minute Hindi Funny Cartoon Video YouTube par upload ho gayi! Video ID:", yt_response.get("id"))
