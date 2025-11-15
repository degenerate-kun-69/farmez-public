# LangChain Agent Architecture Documentation

## Overview

This document explains the LangChain V1.0 architecture used in the Agricultural Advisory System.

## Agent Design Pattern

### 1. ReAct Agent with Tool Calling

The system uses a **ReAct (Reasoning + Acting)** agent pattern:

```
Thought → Action → Observation → Thought → ... → Answer
```

**Benefits:**
- Transparent reasoning process
- Can use multiple tools in sequence
- Self-correcting based on observations
- Maintains conversation context

### 2. Components

#### A. Language Model (Ollama)
```python
llm = Ollama(
    base_url="http://127.0.0.1:11434",
    model="gpt-oss:20b",
    temperature=0.7,      # Creativity vs consistency
    num_ctx=4096,         # Context window
    num_gpu=1,            # GPU acceleration
)
```

**Parameters Explained:**
- `temperature`: Controls randomness (0.0-1.0)
  - 0.0: Deterministic, factual
  - 0.7: Balanced (recommended)
  - 1.0: Creative, varied
- `num_ctx`: How much context the model remembers
- `num_gpu`: Number of GPUs to use (ROCm acceleration)

#### B. Tools

Each tool is a Python function with:
1. **Name**: Identifier for the agent
2. **Function**: The actual implementation
3. **Description**: When and how to use it

```python
Tool(
    name="GetWeatherInfo",
    func=get_weather_info,
    description="Use this to get current weather..."
)
```

**Available Tools:**

1. **GetWeatherInfo**
   - Returns: Temperature, humidity, rainfall, soil moisture
   - Use: When farmer asks about weather or conditions

2. **GetFertilizerRecommendation**
   - Returns: NPK amounts, timing, crop stage
   - Use: When farmer asks about fertilizer amounts

3. **GetApplicationSchedule**
   - Returns: Upcoming schedule, best timing
   - Use: When farmer asks about "when" to apply

4. **GetEnvironmentalImpactInfo**
   - Returns: Sustainability guidelines
   - Use: When discussing environmental concerns

#### C. Prompt Template

The system prompt is crucial for agent behavior:

```python
ChatPromptTemplate.from_messages([
    ("system", system_prompt),           # Instructions
    MessagesPlaceholder("chat_history"), # Conversation memory
    ("human", "{input}"),                # User question
    MessagesPlaceholder("agent_scratchpad") # Agent's thinking
])
```

**System Prompt Guidelines:**
- Define the agent's role and expertise
- Specify data sources available
- Set communication style
- Emphasize safety and accuracy

#### D. Memory

Conversation history is maintained:

```python
self.chat_history = []  # List of HumanMessage and AIMessage

# After each interaction
self.chat_history.append(HumanMessage(content=user_input))
self.chat_history.append(AIMessage(content=agent_response))
```

**Benefits:**
- Context-aware responses
- Can reference previous conversation
- Better multi-turn interactions

## Agent Execution Flow

### Step-by-Step Process

```
1. User Input
   ↓
2. Speech-to-Text (if voice mode)
   ↓
3. Agent receives input + chat_history
   ↓
4. LLM thinks: "I need weather data"
   ↓
5. Agent calls GetWeatherInfo tool
   ↓
6. Tool returns data
   ↓
7. LLM processes observation
   ↓
8. LLM generates response
   ↓
9. Text-to-Speech (if voice mode)
   ↓
10. User hears/reads response
```

### Example Interaction

**User:** "What fertilizer should I use for wheat?"

**Agent Internal Process:**
```
Thought: User wants fertilizer recommendation for wheat.
         I should use GetFertilizerRecommendation tool.

Action: GetFertilizerRecommendation("wheat")

Observation: {
  "nitrogen": 120 kg/hectare,
  "phosphorus": 60 kg/hectare,
  ...
}

Thought: I now have the data. Let me formulate a response
         that's clear and actionable.

Final Answer: "For your wheat crop, I recommend..."
```

## LangChain V1.0 Features Used

### 1. Tool Calling Agent

```python
from langchain.agents import create_tool_calling_agent

agent = create_tool_calling_agent(llm, tools, prompt)
```

**Why Tool Calling?**
- More reliable than older function calling
- Better error handling
- Supports parallel tool execution
- Cleaner API

### 2. AgentExecutor

```python
agent_executor = AgentExecutor(
    agent=agent,
    tools=tools,
    verbose=True,              # Show reasoning
    handle_parsing_errors=True, # Robust error handling
    max_iterations=5           # Prevent infinite loops
)
```

**Configuration:**
- `verbose=True`: Shows agent's thinking process
- `handle_parsing_errors=True`: Graceful error recovery
- `max_iterations=5`: Safety limit on tool calls

### 3. Message Placeholders

```python
MessagesPlaceholder(variable_name="chat_history", optional=True)
```

**Purpose:**
- Inject conversation history
- Maintain context across turns
- Support multi-turn conversations

## Customization Guide

### Adding a New Tool

```python
def get_soil_analysis(location: str) -> str:
    """
    Get soil analysis for a specific location.
    
    Args:
        location: Farm location or GPS coordinates
        
    Returns:
        Soil composition and pH information
    """
    # Your implementation
    soil_data = fetch_soil_data(location)
    return format_soil_report(soil_data)

# Add to tools list
tools.append(
    Tool(
        name="GetSoilAnalysis",
        func=get_soil_analysis,
        description="""Use this tool when farmer asks about soil 
        composition, pH levels, or soil testing results. 
        Requires location as input."""
    )
)
```

### Modifying Agent Behavior

**More Concise Responses:**
```python
temperature=0.3  # More deterministic
# Add to system prompt: "Keep responses brief and to-the-point."
```

**More Creative Responses:**
```python
temperature=0.9  # More varied
# Add to system prompt: "Explain concepts with examples and analogies."
```

**Stricter Tool Usage:**
```python
# In system prompt:
"ALWAYS use tools before answering. Never guess or make assumptions."
```

### Optimizing for Hindi Speakers

```python
# In system prompt:
"""
When responding to Hindi speakers:
1. Use simple, commonly understood words
2. Avoid technical jargon unless necessary
3. Provide measurements in local units (bigha, quintal)
4. Use culturally relevant examples
"""
```

## Performance Optimization

### 1. Context Window Management

```python
# Keep chat history manageable
if len(self.chat_history) > 10:
    self.chat_history = self.chat_history[-10:]
```

**Why?**
- Reduces token usage
- Faster inference
- Prevents context overflow

### 2. Tool Response Formatting

```python
# Return concise, structured data
return f"""Weather:
Temp: {temp}°C
Humidity: {humidity}%
"""

# Instead of verbose descriptions
```

**Why?**
- Less tokens for LLM to process
- Faster response generation
- Clearer information

### 3. Model Selection

**For Production:**
- Use quantized models (q4_0, q5_0)
- Smaller but capable models (7B-13B)
- Balance between quality and speed

**Recommended Models:**
```bash
ollama pull mistral:7b-instruct-q4_0  # Fast, accurate
ollama pull llama2:13b-q4_0          # Balanced
```

## Error Handling

### 1. Tool Errors

```python
def safe_tool_call(func):
    """Decorator for safe tool execution"""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            return f"Error accessing data: {str(e)}"
    return wrapper
```

### 2. LLM Errors

```python
agent_executor = AgentExecutor(
    agent=agent,
    tools=tools,
    handle_parsing_errors=True,  # Automatic retry
    max_iterations=5              # Prevent loops
)
```

### 3. Speech Recognition Errors

```python
# Multiple recognition backends
try:
    text = recognizer.recognize_google(audio)
except:
    # Fallback to offline
    text = recognizer.recognize_sphinx(audio)
```

## Best Practices

### 1. Tool Design
- ✅ Single responsibility per tool
- ✅ Clear, descriptive names
- ✅ Comprehensive docstrings
- ✅ Return structured data
- ❌ Don't make tools do too much
- ❌ Don't overlap tool functionality

### 2. System Prompt
- ✅ Be specific about role and expertise
- ✅ Define available data sources
- ✅ Set communication style
- ✅ Include safety guidelines
- ❌ Don't make it too long
- ❌ Don't contradict yourself

### 3. Agent Configuration
- ✅ Set appropriate max_iterations
- ✅ Enable verbose mode during development
- ✅ Handle errors gracefully
- ✅ Test with edge cases
- ❌ Don't allow infinite loops
- ❌ Don't ignore errors

## Testing

### Unit Testing Tools

```python
def test_weather_tool():
    result = get_weather_info()
    assert "temperature" in result.lower()
    assert "humidity" in result.lower()
    print("✓ Weather tool working")

if __name__ == "__main__":
    test_weather_tool()
```

### Integration Testing

```python
def test_agent_response():
    app = AgriculturalAdvisoryApp()
    response = app.process_query("What is the weather?")
    assert len(response) > 0
    assert "temperature" in response.lower()
    print("✓ Agent responding correctly")
```

## Debugging Tips

### 1. Enable Verbose Mode

```python
agent_executor = AgentExecutor(
    agent=agent,
    tools=tools,
    verbose=True,  # See agent's thinking
)
```

### 2. Check Tool Calls

```python
# Add logging in tools
def get_weather_info(query: str = "") -> str:
    print(f"[TOOL CALL] GetWeatherInfo with query: {query}")
    # ... rest of function
```

### 3. Inspect Chat History

```python
# After interaction
print("Chat History:")
for msg in self.chat_history:
    print(f"{msg.__class__.__name__}: {msg.content[:100]}...")
```

## Future Enhancements

### Potential Improvements

1. **RAG (Retrieval Augmented Generation)**
   - Store agricultural knowledge in vector database
   - Retrieve relevant context before answering
   - More accurate, knowledge-grounded responses

2. **Multi-Agent System**
   - Specialist agent for weather
   - Specialist agent for fertilizers
   - Coordinator agent to route queries

3. **Streaming Responses**
   - Real-time response generation
   - Better user experience
   - Faster perceived performance

4. **Tool Validation**
   - Pydantic models for tool inputs
   - Automatic input validation
   - Type-safe tool calls

## References

- [LangChain Agents Documentation](https://python.langchain.com/docs/modules/agents/)
- [Ollama API Documentation](https://github.com/ollama/ollama/blob/main/docs/api.md)
- [LangChain V1.0 Migration Guide](https://python.langchain.com/docs/changelog/langchain/)

---

**Last Updated**: November 2025
**LangChain Version**: 1.0.7
**Project**: Agricultural Advisory System
