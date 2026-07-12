from faster_whisper import WhisperModel
from openai import OpenAI

# Groq client
client = OpenAI(
    api_key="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",
    base_url="https://api.groq.com/openai/v1"
)

# Load Whisper
model = WhisperModel(
    "base",
    device="cpu",
    compute_type="int8"
)

# Transcribe
segments, info = model.transcribe("audio.mp3")

text = ""

for segment in segments:
    text += segment.text + " "

print("Transcript:")
print(text)

# Send to Groq
response = client.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[
        {
            "role": "user",
            "content": text
        }
    ]
)

print("\nAI Response:")
print(response.choices[0].message.content)