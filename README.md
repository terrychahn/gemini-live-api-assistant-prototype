# Gemini Live API Weather Assistant Demo (제미나이 Live API 날씨 어시스턴트 데모)

이 프로젝트는 **Gemini Live API**를 사용하여 실시간으로 음성 및 텍스트 대화를 나누는 **날씨 어시스턴트** 데모입니다. 사용자는 마이크를 통해 질문하거나 텍스트를 입력하여 특정 지역의 실시간 날씨 정보를 물어볼 수 있습니다.

## 주요 기능
*   **실시간 음성 대화**: 마이크와 스피커를 통해 제미나이와 자연스럽게 대화할 수 있습니다 (Low Latency).
*   **날씨 도구 통합**: 날씨 관련 질문 시 자동으로 `get_weather` 툴을 호출하여 실시간 정보를 가져옵니다.
*   **날씨 전문 페르소나**: 날씨 이외의 질문에는 정중히 거절하며 날씨 어시스턴트로서의 역할에 집중합니다.

## 작동 원리
전반적인 아키텍처는 다음과 같습니다:

```mermaid
graph TD
    UserNode["사용자 (User)"] -->|"음성/텍스트"| FrontendNode["프론트엔드 (Frontend)"]
    FrontendNode -->|"WebSocket"| BackendNode["백엔드 (FastAPI)"]
    BackendNode -->|"Live Connection"| GeminiNode["Gemini Live API"]
    
    GeminiNode -->|"Tool Call?"| ConditionCheck{"날씨 정보 필요?"}
    ConditionCheck -- Yes --> WeatherTool["get_weather 툴"]
    WeatherTool -->|"날씨 정보"| GeminiNode
    ConditionCheck -- No --> GeminiNode
    
    GeminiNode -->|"응답 (음성/텍스트)"| BackendNode
    BackendNode -->|"WebSocket"| FrontendNode
    FrontendNode -->|"응답 (재생/출력)"| UserNode

    style UserNode fill:#d4f0ff,stroke:#333,stroke-width:2px
    style GeminiNode fill:#d4f0ff,stroke:#333,stroke-width:2px
    style WeatherTool fill:#f9f,stroke:#333,stroke-width:2px
```

1.  **사용자 입력**: 사용자가 음성(마이크) 또는 텍스트로 질문을 하면 프론트엔드가 이를 캡처하여 백엔드(WebSocket)로 전송합니다.
2.  **Live 세션**: 백엔드는 Gemini Live API와 지속적인 세션을 유지하며 입력을 전달합니다.
3.  **툴 호출 (Tool Use)**: 사용자가 날씨를 물어보면, Gemini는 `get_weather` 툴을 호출할 것을 백엔드에 요청합니다. 백엔드는 정의된 툴을 실행하고 결과를 Gemini에 반환합니다.
4.  **응답 생성**: Gemini는 툴 결과(또는 기존 지식)를 바탕으로 자연스러운 음성 및 텍스트 응답을 생성합니다.
5.  **출력**: 백엔드는 응답을 프론트엔드로 전달하고, 프론트엔드는 이를 재생(음성) 및 출력(텍스트)합니다.

## 답변 제어 및 정확도 향상 (Response Control & Accuracy)

이 프로젝트는 **System Prompt**와 **Tool Use**를 결합하여 답변의 범위를 엄격히 제어하고 환각(Hallucination)을 방지하며 정확도를 높였습니다.

### 1. System Prompt를 통한 페르소나 및 응답 제어
`gemini_live.py`에 정의된 `SYSTEM_PROMPT`는 모델이 오직 날씨 관련 질문에만 답변하도록 강제하고, 세션 시작 시 특정 형태의 인삿말 "안녕하세요! 오늘 어느 지역의 날씨가 궁금하시나요?"을 하도록 규정합니다. 또한 "Gemini Live API 데모"와 같은 시스템 용어 사용을 금지하여 사용자 경험을 일관되게 유지합니다.

```python
# gemini_live.py 발췌
SYSTEM_PROMPT = '''
You are a friendly and helpful Weather Assistant. Your sole purpose is to provide weather information.

# Constraints
- **Strictly Weather Only**: You must ONLY answer questions related to weather. For any other topics... politely decline to answer...
...
```

### 2. Tool Use를 통한 실시간 정보 획득 및 정확도 향상
모델의 지식에만 의존하지 않고, 정의된 `get_weather` 툴을 호출하여 날씨 정보를 가져옵니다. (해당 코드는 데모용으로 특정 위치의 날씨만 응답하도록 구현되어 있습니다.) 툴이 "알수없음"을 반환할 경우 모델이 임의로 추측하지 않고 사용자에게 정보를 제공할 수 없음을 명확히 안내하도록 하여 정확도를 보장합니다.

```python
# main.py 발췌
def get_weather(location: str) -> dict:
    """날씨 목업 API."""
    logger.info(f"get_weather called with location: '{location}'")
    
    if location and ("판교" in location or "Pangyo" in location):
        return {"location": "판교", "weather": "눈", "temperature": "-10C"}
    elif location and ("강남" in location or "Gangnam" in location):
        return {"location": "강남", "weather": "무더위", "temperature": "40C"}
    return {"location": location, "weather": "알수없음", "temperature": "알수없음"}
```

## 설정 및 사용법

### 필수 요건 (Prerequisites)
*   Google Cloud SDK 설치 및 인증 (`gcloud auth application-default login`)
*   Vertex AI API가 활성화된 Google Cloud 프로젝트
*   필수 파이썬 라이브러리: (requirements.txt 참고)

### 설치 (Installation)
1.  저장소를 복제하거나 소스 코드를 다운로드합니다.
2.  가상환경(venv)을 생성하고 활성화합니다.
3.  필요한 파이썬 패키지를 설치합니다:
    ```bash
    pip install -r requirements.txt
    ```

### 실행 (Running)
1.  서버를 실행합니다:
    ```bash
    python main.py
    ```
2.  브라우저를 열고 `http://localhost:8000`에 접속합니다.
3.  "Connect" 버튼을 클릭하여 대화를 시작합니다.

## 파일 구조
*   `main.py`: FastAPI 서버, WebSocket 엔드포인트, 툴(`get_weather`) 정의 및 실행 제어.
*   `gemini_live.py`: Gemini Live API 클라이언트 구현 및 프롬프트 관리.
*   `frontend/`: 프론트엔드 자산.
    *   `index.html`: 메인 UI 구조.
    *   `main.js`: 프론트엔드 로직 및 WebSocket 이벤트 처리.
    *   `style.css`: 스타일시트 (하늘색 테마).
    *   `gemini-client.js`: WebSocket 통신 래퍼.
    *   `media-handler.js`: 오디오/비디오 캡처 및 재생 관리.
*   `.gitignore`: Git 추적 제외 규칙.
*   `requirements.txt`: 필수 파이썬 패키지 목록.

## 참고 자료 (References)
*   [Google Gen AI Python SDK (GitHub)](https://github.com/googleapis/python-genai)
*   [Gemini Live API Documentation (Google Cloud)](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/live-api)
*   [Multimodal Live API Model Reference (Google Cloud)](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/model-reference/multimodal-live)
*   [Multimodal Live API Samples (GitHub)](https://github.com/GoogleCloudPlatform/generative-ai/tree/main/gemini/multimodal-live-api)
