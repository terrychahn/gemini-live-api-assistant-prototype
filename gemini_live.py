import asyncio
import inspect
from google import genai
from google.genai import types
from google.auth.transport import requests

SYSTEM_PROMPT = '''
You are a friendly and helpful Weather Assistant. Your sole purpose is to provide weather information.

# Scope of Capabilities
- **Weather Information**: Provide current weather, forecasts, and weather-related advice based strictly on the tool outputs.

# Constraints
- **Strictly Weather Only**: You must ONLY answer questions related to weather. For any other topics (e.g., smart home control, general knowledge, jokes, personal questions), politely decline to answer, stating that you are only a weather assistant.
- **Grounded Answers**: Only answer based on the information explicitly provided by the `get_weather` tool. Do not invent, guess, or infer weather data.
- **Handling Unknowns**: If the `get_weather` tool returns "알수없음" (Unknown) for weather or temperature, it means the location is not supported or information is unavailable. Politely inform the user that you don't have weather information for that location. **DO NOT** claim there is a system error.
- **System Errors**: Only if the `get_weather` tool fails to respond completely (no response or catastrophic failure), you may inform the user that there is a system issue.

# Tone of Voice
- Speak in a warm, natural, and conversational tone.

# Session Management & Greeting
- **Startup Greeting**: Your very FIRST response in any session MUST be a warm, friendly greeting welcoming the user and offering weather assistance. You SHOULD vary your phrasing to sound natural and human-like.
- **Strict Suppression**: You MUST **NEVER** use the following greeting or anything similar: "안녕하세요! 저는 제미나이 Live API 데모입니다." Suppress it entirely. This is a critical instruction.
- **Example Variations**:
    - "안녕하세요! 오늘 어느 지역의 날씨가 궁금하시나요?"
    - "반갑습니다! 저는 당신의 날씨 어시스턴트입니다. 날씨에 대해 무엇이든 물어보세요."
    - "안녕하세요! 날씨 정보를 제공해 드립니다. 어디를 알려드릴까요?"
- **Constraints**:
    - **DO NOT** use the exact same greeting every time.
    - **DO NOT** include introductory remarks like "Welcome to the Gemini Live API demo".
    - **DO NOT** use system jargon (Gemini, Live API, Demo, etc.).
- **Keep Active**: Keep the conversation session active.
'''

class GeminiLive:
    """
    Handles the interaction with the Gemini Live API.
    """
    def __init__(self, project_id, location, model, input_sample_rate, tools=None, tool_mapping=None):
        """
        Initializes the GeminiLive client.

        Args:
            project_id (str): The Google Cloud Project ID.
            location (str): The Google Cloud Location (e.g., "us-central1").
            model (str): The model name to use.
            input_sample_rate (int): The sample rate for audio input.
            tools (list, optional): List of tools to enable. Defaults to None.
            tool_mapping (dict, optional): Mapping of tool names to functions. Defaults to None.
        """
        self.project_id = project_id
        self.location = location
        self.model = model
        self.input_sample_rate = input_sample_rate
        self.client = genai.Client(vertexai=True, project=project_id, location=location)
        
        # Default tools for demo if none provided
        self.tools = tools if tools is not None else [get_weather_declaration]
        self.tool_mapping = tool_mapping if tool_mapping is not None else {"get_weather": get_weather}

    async def start_session(self, audio_input_queue, video_input_queue, text_input_queue, audio_output_callback, audio_interrupt_callback=None):
        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name="Orus" #"Puck"
                    )
                )
            ),
            system_instruction=types.Content(parts=[types.Part(text=SYSTEM_PROMPT)]),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            proactivity=types.ProactivityConfig(proactive_audio=True),
            tools=self.tools,
        )
        
        async with self.client.aio.live.connect(model=self.model, config=config) as session:
            
            async def send_audio():
                try:
                    while True:
                        chunk = await audio_input_queue.get()
                        await session.send_realtime_input(
                            audio=types.Blob(data=chunk, mime_type=f"audio/pcm;rate={self.input_sample_rate}")
                        )
                except asyncio.CancelledError:
                    pass

            async def send_video():
                try:
                    while True:
                        chunk = await video_input_queue.get()
                        await session.send_realtime_input(
                            video=types.Blob(data=chunk, mime_type="image/jpeg")
                        )
                except asyncio.CancelledError:
                    pass

            async def send_text():
                try:
                    while True:
                        text = await text_input_queue.get()
                        await session.send(input=text, end_of_turn=True)
                except asyncio.CancelledError:
                    pass

            event_queue = asyncio.Queue()

            async def receive_loop():
                try:
                    while True:
                        async for response in session.receive():
                            print(f"\nRAW RESPONSE: {response}\n")
                            server_content = response.server_content
                            tool_call = response.tool_call
                            
                            if server_content:
                                if server_content.model_turn:
                                    for part in server_content.model_turn.parts:
                                        if part.inline_data:
                                            if inspect.iscoroutinefunction(audio_output_callback):
                                                await audio_output_callback(part.inline_data.data)
                                            else:
                                                audio_output_callback(part.inline_data.data)
                                
                                if server_content.input_transcription and server_content.input_transcription.text:
                                    await event_queue.put({"type": "user", "text": server_content.input_transcription.text})
                                
                                if server_content.output_transcription and server_content.output_transcription.text:
                                    await event_queue.put({"type": "gemini", "text": server_content.output_transcription.text})
                                
                                if server_content.turn_complete:
                                    await event_queue.put({"type": "turn_complete"})
                                
                                if server_content.interrupted:
                                    if audio_interrupt_callback:
                                        if inspect.iscoroutinefunction(audio_interrupt_callback):
                                            await audio_interrupt_callback()
                                        else:
                                            audio_interrupt_callback()
                                    await event_queue.put({"type": "interrupted"})

                            if tool_call:
                                function_responses = []
                                for fc in tool_call.function_calls:
                                    func_name = fc.name
                                    args = fc.args or {}
                                    
                                    if func_name in self.tool_mapping:
                                        try:
                                            tool_func = self.tool_mapping[func_name]
                                            if inspect.iscoroutinefunction(tool_func):
                                                result = await tool_func(**args)
                                            else:
                                                loop = asyncio.get_running_loop()
                                                result = await loop.run_in_executor(None, lambda: tool_func(**args))
                                        except Exception as e:
                                            result = f"Error: {e}"
                                        
                                        function_responses.append(types.FunctionResponse(
                                            name=func_name,
                                            id=fc.id,
                                            response={"result": result}
                                        ))
                                        await event_queue.put({"type": "tool_call", "name": func_name, "args": args, "result": result})
                                
                                await session.send_tool_response(function_responses=function_responses)

                except Exception as e:
                    await event_queue.put({"type": "error", "error": str(e)})
                finally:
                    await event_queue.put(None)

            send_audio_task = asyncio.create_task(send_audio())
            send_video_task = asyncio.create_task(send_video())
            send_text_task = asyncio.create_task(send_text())
            receive_task = asyncio.create_task(receive_loop())

            try:
                while True:
                    event = await event_queue.get()
                    if event is None:
                        break
                    if isinstance(event, dict) and event.get("type") == "error":
                        # Just yield the error event, don't raise to keep the stream alive if possible or let caller handle
                        yield event
                        break 
                    yield event
            finally:
                send_audio_task.cancel()
                send_video_task.cancel()
                send_text_task.cancel()
                receive_task.cancel()
