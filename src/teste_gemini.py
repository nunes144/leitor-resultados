from google import genai

client = genai.Client()

resposta = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents="Responda apenas com a palavra: funcionando",
)

print(resposta.text)