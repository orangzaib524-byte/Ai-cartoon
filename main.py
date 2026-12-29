import os, json, requests, asyncio
import edge_tts
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# User ka diya hua prompt hasil karna
user_topic = os.environ.get("USER_PROMPT", "Ek shararti billi aur doggy ki funny kahani")
print("🎬 Topic mila hai:", user_topic)

# 1. Gemini se Funny Cartoon Script aur Image Prompts banwana
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
prompt = f"""
Create a hilarious, comedic 5-scene cartoon story in simple, lively Urdu (written in Urdu script) based on this idea: "{user_topic}".
Make the dialogues funny, dramatic, and entertaining!
Return strictly valid JSON in this exact format:
{{
  "title": "Catchy Funny Urdu Cartoon Title",
  "description": "Funny Urdu Cartoon Story: {user_topic} #funnycartoon #urdustories #cartoon",
  "scenes": [
    {{
      "narration": "Scene 1 funny Urdu voiceover dialogue",
      "image_prompt": "3D Pixar Disney style funny exaggerated cartoon scene, vibrant colors, expressive comedic characters, ..."
    }}
  ]
}}
"""

response = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
clean_json = response.text.replace("```json", "").replace("```", "").strip()
data = json.loads(clean_json)

# 2. Har scene ki Image, Zoom Effect aur Urdu Voiceover banana
async def generate_voice(text, filename):
    # Urdu voice (ur-PK-AsadNeural) thori tez aur lively rate par
    communicate = edge_tts.Communicate(text, "ur-PK-AsadNeural", rate="+5%")
    await communicate.save(filename)

clips = []
for i, scene in enumerate(data["scenes"]):
    img_path = f"scene_{i}.jpg"
    aud_path = f"scene_{i}.mp3"
    
    # Free AI Funny Cartoon Image
    encoded_prompt = requests.utils.quote(scene["image_prompt"] + ", 3d animation style, funny facial expressions, bright lighting, 4k")
    img_url = "".join(["https://", "image.pollinations.ai/prompt/", encoded_prompt, "?width=1280&height=720&nologo=true"])
    
    img_data = requests.get(img_url).content
    with open(img_path, "wb") as f:
        f.write(img_data)
        
    # Free Urdu Voiceover
    asyncio.run(generate_voice(scene["narration"], aud_path))
    
    audio = AudioFileClip(aud_path)
    duration = audio.duration + 0.3
    
    # Image par smooth Zoom-in effect lagana taake animated lage
    clip = (
        ImageClip(img_path)
        .set_duration(duration)
        .resize(lambda t: 1 + 0.04 * t)
        .set_position(("center", "center"))
        .set_audio(audio)
    )
    clips.append(clip)

# 3. Saare Scenes ko jor kar Video Render karna
final_video = concatenate_videoclips(clips, method="compose")
final_video.write_videofile("output.mp4", fps=24, codec="libx264", audio_codec="aac")

# 4. Direct YouTube par Upload karna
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
            "categoryId": "23" # 23 = Comedy category
        },
        "status": {
            "privacyStatus": "private" # Jab aap chahein YouTube Studio se Public kar dein
        }
    },
    media_body=MediaFileUpload("output.mp4")
)
yt_response = request.execute()
print("✅ Funny Cartoon Video YouTube par upload ho gayi! Video ID:", yt_response.get("id"))
