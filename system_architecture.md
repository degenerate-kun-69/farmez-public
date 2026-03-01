# 1. High-level System Design 

```mermaid
graph TB
    subgraph "Client Layer"
        Browser["Browser (index.html)"]
        CLI["CLI (main.py)"]
        Mic["Microphone"]
        Speaker["Speaker"]
    end

    subgraph "Presentation Layer (Flask - app.py)"
        FlaskApp["Flask Web Server<br/>:5000 (HTTP/HTTPS)"]
        StaticFiles["Static Assets<br/>(Static/styles.css)"]
        Templates["Templates<br/>(Templates/index.html)"]
        JSFiles["JavaScript<br/>(JS/script.js)"]
        CORS["CORS Middleware"]
        ErrorHandlers["Error Handlers<br/>(404, 500)"]
    end

    subgraph "API Layer"
        HealthAPI["GET /api/health"]
        SensorAPI["GET /api/sensor"]
        ChatAPI["POST /api/chat"]
        TranscribeAPI["POST /api/transcribe"]
        RecommendAPI["GET|POST /api/recommendation"]
        CropsAPI["GET /api/crops"]
        FertilizersAPI["GET /api/fertilizers"]
        HistoryAPI["GET /api/history/:id"]
    end

    subgraph "AI Agent Layer (main.py)"
        AgentFactory["create_agricultural_agent()"]
        LangChainAgent["LangChain ReAct Agent<br/>(create_agent)"]
        SystemPrompt["System Prompt<br/>(Agricultural Expert)"]
        ChatHistory["Chat History<br/>(In-Memory)"]
        SpeechProcessor["SpeechProcessor<br/>(STT + TTS)"]
    end

    subgraph "Tool Layer"
        WeatherTool["GetWeatherInfo"]
        FertilizerTool["GetFertilizerRecommendation"]
        ScheduleTool["GetApplicationSchedule"]
        EnvironmentTool["GetEnvironmentalImpactInfo"]
    end

    subgraph "Data Layer (dataloader.py)"
        FertilizerDataset["FertilizerDataset<br/>(Pandas DataFrame)"]
        Sensor["Sensor Simulator<br/>(Random CSV Sampling)"]
        NPKLoader["NPK Composition<br/>Loader"]
    end

    subgraph "Data Storage"
        CSV["data/fertilizer_dataset.csv<br/>(8000+ records)"]
        JSON["data/fertilizer_npk_values.json"]
    end

    subgraph "External Services"
        Ollama["Ollama Server<br/>localhost:11434<br/>(GPT-OSS:20B)"]
        GoogleSTT["Google Speech API"]
        SphinxSTT["PocketSphinx<br/>(Offline Fallback)"]
    end

    Browser -->|HTTP/HTTPS| FlaskApp
    CLI -->|Direct Python| AgentFactory
    Mic -->|Audio| SpeechProcessor
    SpeechProcessor -->|Text| CLI
    Speaker <-->|Audio| SpeechProcessor

    FlaskApp --> StaticFiles
    FlaskApp --> Templates
    FlaskApp --> JSFiles
    FlaskApp --> CORS
    FlaskApp --> ErrorHandlers

    FlaskApp --> HealthAPI
    FlaskApp --> SensorAPI
    FlaskApp --> ChatAPI
    FlaskApp --> TranscribeAPI
    FlaskApp --> RecommendAPI
    FlaskApp --> CropsAPI
    FlaskApp --> FertilizersAPI
    FlaskApp --> HistoryAPI

    ChatAPI --> LangChainAgent
    TranscribeAPI --> GoogleSTT
    TranscribeAPI --> SphinxSTT
    SensorAPI --> Sensor
    RecommendAPI --> FertilizerDataset
    CropsAPI --> FertilizerDataset
    FertilizersAPI --> FertilizerDataset

    AgentFactory --> LangChainAgent
    LangChainAgent --> SystemPrompt
    LangChainAgent --> ChatHistory
    LangChainAgent --> Ollama

    LangChainAgent --> WeatherTool
    LangChainAgent --> FertilizerTool
    LangChainAgent --> ScheduleTool
    LangChainAgent --> EnvironmentTool

    WeatherTool --> Sensor
    FertilizerTool --> Sensor
    FertilizerTool --> FertilizerDataset
    FertilizerTool --> NPKLoader
    ScheduleTool --> Sensor

    Sensor --> FertilizerDataset
    FertilizerDataset --> CSV
    NPKLoader --> JSON

    SpeechProcessor --> GoogleSTT
    SpeechProcessor --> SphinxSTT
```
# 2. Low-Level System Design
## 2.1 Module Dependency Map
```mermaid
graph LR
    subgraph "Entry Points"
        A["app.py<br/>(Web Entry)"]
        B["main.py<br/>(CLI Entry)"]
    end

    subgraph "Core Modules"
        C["dataloader.py"]
        D["config_template.py"]
    end

    subgraph "Frontend Assets"
        E["Templates/index.html"]
        F["Static/styles.css"]
        G["JS/script.js"]
    end

    subgraph "Infrastructure"
        H["setup.sh"]
        I["run.sh"]
        J["generate_cert.sh"]
        K["requirements.txt"]
    end

    subgraph "External Libraries"
        L["Flask / Flask-CORS"]
        M["LangChain / langchain_openai"]
        N["speech_recognition / pyttsx3 / pydub"]
        O["pandas / numpy"]
    end

    A -->|imports| B
    A -->|imports| C
    B -->|imports| C
    A -->|serves| E
    A -->|serves| F
    A -->|serves| G
    A -->|uses| L
    B -->|uses| M
    B -->|uses| N
    C -->|uses| O
    H -->|installs| K
    I -->|launches| A
    J -->|generates| certs["certs/"]
```
## 2.2 UML Class Diagram 
```mermaid
classDiagram
    class FertilizerDataset {
        -Path dataset_path
        -int update_interval
        -DataFrame df
        -float last_update
        +__init__(dataset_path: str, update_interval: int)
        +load_dataset() void
        +should_update() bool
        +get_recommendation(temperature, humidity, moisture, soil_type, crop_type) Dict
        +get_all_crops() List~str~
        +get_all_soil_types() List~str~
        +get_all_fertilizers() List~str~
        +get_crop_statistics(crop_type: str) Dict
    }

    class Sensor {
        -FertilizerDataset dataset
        -Dict current_reading
        -float last_reading_time
        -int reading_interval
        +__init__(dataset: FertilizerDataset)
        +get_reading(force_new: bool) Dict
        -_generate_mock_reading() Dict
        +get_formatted_reading() str
        +simulate_sensor_drift(drift_amount: float) void
    }

    class SpeechProcessor {
        -Recognizer recognizer
        -Microphone microphone
        -Engine tts_engine
        +__init__()
        +listen_and_transcribe(language: str) Optional~str~
        +speak(text: str) void
    }

    class AgriculturalAdvisoryApp {
        -SpeechProcessor speech_processor
        -Agent agent
        -List chat_history
        -str language
        +__init__()
        +select_language() void
        +process_query(user_input: str) str
        +run_voice_mode() void
        +run_text_mode() void
        +run() void
    }

    class FlaskApp {
        <<Flask Application>>
        -FertilizerDataset dataset
        -Sensor sensor
        -Dict npk_data
        -Agent agent
        -Dict conversation_history
        +index() Response
        +health_check() Response
        +get_sensor_data() Response
        +get_recommendation() Response
        +chat() Response
        +transcribe_audio() Response
        +get_crops() Response
        +get_fertilizers() Response
        +get_history(session_id) Response
    }

    FertilizerDataset "1" --o "1" Sensor : dataset
    Sensor "1" --o "1" AgriculturalAdvisoryApp : via agent tools
    SpeechProcessor "1" --o "1" AgriculturalAdvisoryApp : speech_processor
    FertilizerDataset "1" --o "1" FlaskApp : dataset
    Sensor "1" --o "1" FlaskApp : sensor

    class LangChainTools {
        <<Tool Functions>>
        +get_weather_info(query: str) str
        +get_fertilizer_recommendation(crop_type: str) str
        +get_application_schedule(days_ahead: int) str
        +get_environmental_impact_info(query: str) str
    }

    Sensor "1" --> "1" LangChainTools : reads from
    FertilizerDataset "1" --> "1" LangChainTools : queries
```
## 2.3 Sequence Diagram for chat request flow
```mermaid
sequenceDiagram
    actor Farmer
    participant Browser as Browser (JS/script.js)
    participant Flask as Flask (app.py)
    participant Agent as LangChain Agent
    participant LLM as Ollama LLM<br/>(GPT-OSS:20B)
    participant Tools as Agent Tools
    participant Sensor as Sensor Simulator
    participant Dataset as FertilizerDataset
    participant CSV as CSV/JSON Files

    Farmer->>Browser: Types "What fertilizer for wheat?"
    Browser->>Flask: POST /api/chat<br/>{"message": "...", "session_id": "abc"}
    Flask->>Flask: Validate input & session
    Flask->>Agent: agent.invoke({"messages": [HumanMessage]})
    Agent->>LLM: Send system prompt + user message
    
    Note over LLM: ReAct Reasoning:<br/>Thought → Action → Observation

    LLM-->>Agent: Action: call GetFertilizerRecommendation("wheat")
    Agent->>Tools: GetFertilizerRecommendation("wheat")
    Tools->>Sensor: get_reading()
    Sensor->>Dataset: df.sample(n=1)
    Dataset->>CSV: Read cached DataFrame
    CSV-->>Dataset: Row data
    Dataset-->>Sensor: Random row + noise
    Sensor-->>Tools: {temperature, humidity, moisture, soil_type, crop_type}
    Tools->>Dataset: get_recommendation(temp, humidity, moisture, soil, crop)
    Dataset->>Dataset: Nearest-neighbor matching (Euclidean distance)
    Dataset-->>Tools: {fertilizer_name, N, P, K, match_quality}
    Tools-->>Agent: Formatted recommendation string
    
    Agent->>LLM: Observation: [recommendation data]
    LLM-->>Agent: Final Answer: "For your wheat crop, I recommend..."
    Agent-->>Flask: Response with agent message
    Flask->>Flask: Store in conversation_history
    Flask-->>Browser: {"success": true, "response": "..."}
    Browser-->>Farmer: Display response in chat UI
```
## 2.4 Sequence Diagram for Voice Transcription Flow
```mermaid
sequenceDiagram
    actor Farmer
    participant Browser as Browser (JS/script.js)
    participant Flask as Flask (app.py)
    participant PydubConv as Pydub Converter
    participant SpeechRec as SpeechRecognition
    participant Google as Google Speech API
    participant Sphinx as PocketSphinx (Fallback)

    Farmer->>Browser: Clicks mic button, speaks
    Browser->>Browser: MediaRecorder captures WebM audio
    Browser->>Flask: POST /api/transcribe<br/>multipart/form-data {audio, language}
    Flask->>Flask: Save to temp .webm file
    Flask->>PydubConv: Convert WebM → WAV (16kHz mono)
    PydubConv-->>Flask: WAV file path
    Flask->>SpeechRec: recognize_google(audio, language)
    SpeechRec->>Google: Send audio for recognition
    
    alt Google succeeds
        Google-->>SpeechRec: Transcribed text
        SpeechRec-->>Flask: text
        Flask-->>Browser: {"success": true, "text": "...", "method": "google"}
    else Google fails (UnknownValueError)
        Flask->>SpeechRec: recognize_sphinx(audio)
        SpeechRec->>Sphinx: Offline recognition
        alt Sphinx succeeds
            Sphinx-->>SpeechRec: text
            SpeechRec-->>Flask: text
            Flask-->>Browser: {"success": true, "text": "...", "method": "sphinx"}
        else Sphinx fails
            Flask-->>Browser: {"success": false, "error": "Could not understand audio"}
        end
    end
    
    Flask->>Flask: Cleanup temp files
    Browser-->>Farmer: Display transcribed text / error
```
## 2.5 Data Flow Diagram
```mermaid
flowchart TD
    subgraph "Data Sources"
        CSV["fertilizer_dataset.csv<br/>(8000+ rows)"]
        NPK_JSON["fertilizer_npk_values.json"]
    end

    subgraph "Data Loading (dataloader.py)"
        LoadCSV["pd.read_csv()<br/>+ Column rename (Temparature→Temperature)<br/>+ Validation"]
        LoadJSON["json.load()<br/>NPK compositions"]
        DF["Pandas DataFrame<br/>(In-Memory Cache)"]
        NPK_Dict["NPK Dict<br/>{fertilizer → {N%, P%, K%}}"]
    end

    subgraph "Sensor Simulation"
        RandomSample["df.sample(n=1)<br/>+ Gaussian noise"]
        CachedReading["Cached Reading<br/>(60s TTL)"]
    end

    subgraph "Recommendation Engine"
        Filter["Filter by Soil+Crop Type<br/>(exact match → crop match → all)"]
        NearestNeighbor["Nearest Neighbor<br/>Euclidean Distance:<br/>((ΔT/10)² + (ΔH/20)² + (ΔM/20)²)"]
        Enrich["Enrich with NPK<br/>composition data"]
        Result["Recommendation:<br/>Fertilizer, N-P-K rates,<br/>match quality"]
    end

    CSV --> LoadCSV --> DF
    NPK_JSON --> LoadJSON --> NPK_Dict
    DF --> RandomSample --> CachedReading
    DF --> Filter --> NearestNeighbor --> Enrich --> Result
    NPK_Dict --> Enrich
    CachedReading --> Filter
```
# 3. Deployment Diagram
```mermaid
graph TB
    subgraph "Farmer's Device"
        Mobile["📱 Mobile Browser<br/>or Desktop"]
    end

    subgraph "Application Server (Single Machine)"
        subgraph "Python Runtime"
            Flask["Flask App<br/>(:5000, HTTP/HTTPS)"]
            Agent["LangChain Agent<br/>(In-Process)"]
        end
        
        subgraph "Ollama Runtime"
            OllamaServer["Ollama Server<br/>(:11434)"]
            GPTModel["GPT-OSS:20B Model<br/>(AMD ROCm GPU)"]
        end

        subgraph "File System"
            DataDir["data/<br/>CSV + JSON"]
            CertsDir["certs/<br/>SSL Certs"]
        end
    end

    subgraph "External APIs"
        GoogleSpeech["Google Speech-to-Text<br/>(Cloud, optional)"]
    end

    Mobile -->|HTTPS/HTTP| Flask
    Flask -->|OpenAI-compatible API| OllamaServer
    OllamaServer --> GPTModel
    Flask --> DataDir
    Flask --> CertsDir
    Flask -.->|Speech transcription| GoogleSpeech
```
# 4. State Diagram (Agent ReAct loop)
```mermaid
stateDiagram-v2
    [*] --> ReceiveInput: User sends message
    
    ReceiveInput --> ThinkingPhase: Pass to LLM with system prompt
    
    ThinkingPhase --> ToolSelection: LLM decides tool needed
    ThinkingPhase --> DirectAnswer: LLM has enough info
    
    ToolSelection --> ExecuteTool: Call selected tool
    
    ExecuteTool --> GetWeatherInfo: Weather query
    ExecuteTool --> GetFertilizerRec: Fertilizer query
    ExecuteTool --> GetSchedule: Schedule query
    ExecuteTool --> GetEnvImpact: Environmental query
    
    GetWeatherInfo --> Observation: Return sensor data
    GetFertilizerRec --> Observation: Return NPK recommendation
    GetSchedule --> Observation: Return schedule
    GetEnvImpact --> Observation: Return guidelines
    
    Observation --> ThinkingPhase: Process observation (iterate)
    
    state ThinkingPhase {
        [*] --> Reason
        Reason --> DecideAction
        DecideAction --> [*]
    }
    
    DirectAnswer --> FormatResponse: Generate natural language
    FormatResponse --> UpdateHistory: Append to chat history
    UpdateHistory --> [*]: Return response to user

    note right of ExecuteTool
        max_iterations = 5
        (prevents infinite loops)
    end note
```
# 5. API endpoints

| Method   | Endpoint              | Description               | Input                                                              | Output                                    |
| -------- | --------------------- | ------------------------- | ------------------------------------------------------------------ | ----------------------------------------- |
| GET      | `/`                   | Serve frontend SPA        | —                                                                  | HTML                                      |
| GET      | `/api/health`         | Health check              | —                                                                  | `{status, agent_status, dataset_records}` |
| GET      | `/api/sensor`         | Sensor readings           | `?force_new=true`                                                  | `{temperature, humidity, moisture, ...}`  |
| POST     | `/api/chat`           | Chat with agent           | `{message, session_id}`                                            | `{response, session_id}`                  |
| POST     | `/api/transcribe`     | Speech-to-text            | `FormData {audio, language}`                                       | `{text, method}`                          |
| GET/POST | `/api/recommendation` | Fertilizer recommendation | Optional `{temperature, humidity, moisture, soil_type, crop_type}` | `{fertilizer_name, N, P, K}`              |
| GET      | `/api/crops`          | List crop types           | —                                                                  | `{crops: [...]}`                          |
| GET      | `/api/fertilizers`    | List fertilizers + NPK    | —                                                                  | `{fertilizers: [...]}`                    |
| GET      | `/api/history/:id`    | Chat history              | `:session_id`                                                      | `{history: [...]}`                        |


