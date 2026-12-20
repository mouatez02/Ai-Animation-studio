import json
import httpx
from app.core.config import get_settings
from app.models.schemas import AnimationSpec, Character, Scene

SYSTEM = '''Return JSON only: {title,width,height,fps,duration_seconds,scenes}. Each scene has narration (spoken text, may be empty), caption, background (hex), character {name,x,shirt_color,emotion}. Use 720x1280, 20 fps, 1-5 scenes. emotion is happy, neutral or surprised. Create a simple 2D cartoon storyboard. No code.'''

class AnimationAgent:
    async def create(self, prompt: str, duration: int) -> AnimationSpec:
        cfg = get_settings()
        api_key = cfg.gemini_api_key or cfg.llm_api_key
        if not all((cfg.llm_base_url, api_key, cfg.llm_model)):
            return self.fallback(prompt, duration)
        try:
            async with httpx.AsyncClient(timeout=cfg.llm_timeout_seconds) as client:
                response = await client.post(cfg.llm_base_url.rstrip('/') + '/chat/completions',
                    headers={'Authorization': f'Bearer {api_key}'}, json={
                    'model': cfg.llm_model, 'response_format': {'type': 'json_object'},
                    'messages': [{'role':'system','content':SYSTEM}, {'role':'user','content':f'{duration}s: {prompt}'}]})
                if response.is_error:
                    detail = response.text[:1000].replace(api_key, '[REDACTED]')
                    raise RuntimeError(f'LLM provider returned HTTP {response.status_code}: {detail}')
                data = json.loads(response.json()['choices'][0]['message']['content'])
                data['duration_seconds'] = duration
                return AnimationSpec.model_validate(data)
        except RuntimeError:
            raise
        except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError) as exc:
            raise RuntimeError(f'AI planning failed: {exc}') from exc

    @staticmethod
    def fallback(prompt: str, duration: int) -> AnimationSpec:
        return AnimationSpec(title='First story', duration_seconds=duration, scenes=[
            Scene(narration=prompt, caption=prompt[:65], background='#DCEAF7', character=Character()),
            Scene(narration='The story continues.', caption='The story continues', background='#F7E6D5', character=Character(x=.68, emotion='surprised'))])

def demo_spec() -> AnimationSpec:
    return AnimationSpec(title='Milo says hello', duration_seconds=4, scenes=[
        Scene(narration='Hello! Welcome to my little world.', caption='Hello, world!', background='#DCEAF7'),
        Scene(narration='Let us create something wonderful.', caption='Let us create!', background='#F7E6D5', character=Character(x=.65))])
