
import asyncio
import os
import edge_tts


async def generate_voice(
    text,
    output_file,
    voice="bn-BD-PradeepNeural"
):
    if not text or not text.strip():
        raise ValueError("বাংলা স্ক্রিপ্ট খালি")

    os.makedirs(
        os.path.dirname(output_file) or ".",
        exist_ok=True
    )

    communicate = edge_tts.Communicate(
        text.strip(),
        voice
    )

    await communicate.save(output_file)

    if not os.path.exists(output_file):
        raise RuntimeError("Voice তৈরি হয়নি")

    return output_file


def create_voice(text, output_file, voice="bn-BD-PradeepNeural"):
    asyncio.run(
        generate_voice(text, output_file, voice)
    )

    return output_file
