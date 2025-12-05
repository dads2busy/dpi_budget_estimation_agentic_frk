# agents/base_agent.py
"""
Base Agent - Foundation class for all intelligence budget estimation agents.

Provides common functionality for:
- Structured output parsing
- JSON validation and cleanup
- Error handling and retry logic
- Logging and debugging
"""

import json
from typing import Any

from pydantic import BaseModel
from pydantic_ai import Agent

from config import logger


class BaseIntelligenceAgent:
    """Base class for all intelligence budget estimation agents."""

    def __init__(
        self,
        model: Any,
        agent_name: str,
        instructions: str,
        output_type: type[BaseModel] | None = None,
        max_retries: int = 3,
    ):
        """
        Initialize base agent.

        Args:
            model: Pydantic AI model (OpenAI-compatible, configured for Ollama)
            agent_name: Unique identifier for this agent
            instructions: System prompt / agent instructions
            output_type: Pydantic model class for structured output
            max_retries: Maximum retry attempts for failed runs
        """
        self.agent_name = agent_name
        self.max_retries = max_retries
        self.output_type = output_type

        # For structured output, add JSON formatting instruction
        if output_type:
            enhanced_instructions = f"""{instructions}

## CRITICAL OUTPUT FORMAT REQUIREMENTS

You MUST respond with VALID JSON ONLY. Follow these rules:

1. **Language**: English only
2. **Format**: Valid JSON object only (no markdown, no explanations, no schema)
3. **Booleans**: Use true/false (not "true"/"false" strings)
4. **Numbers**: Use numeric values (not strings like "123")
5. **Null values**: Avoid if possible. Use 0, "", [], or {{}} for empty values
6. **Lists**: Use [] for empty lists, not null
7. **Objects**: Use {{}} for empty objects, not null

**Good Example:**
{{
  "field1": "value1",
  "field2": true,
  "field3": 123,
  "field4": ["item1", "item2"],
  "field5": {{"key": "value"}}
}}

**Bad Examples:**
- Wrapping in markdown: ```
- Including schema definitions
- Using string booleans: "true" instead of true
- Using null unnecessarily
"""
            self.agent = Agent(model, system_prompt=enhanced_instructions)
        else:
            self.agent = Agent(model, system_prompt=instructions)

        logger.info(f"Initialized {agent_name}")

    def run(self, prompt: str, **kwargs) -> Any:
        """
        Run agent synchronously with structured output parsing.

        Args:
            prompt: User message/task description
            **kwargs: Additional context passed to agent

        Returns:
            ResultWrapper with .data attribute containing structured output

        Raises:
            ValueError: If structured output cannot be parsed
        """
        try:
            logger.debug(f"{self.agent_name} processing: {prompt[:100]}...")

            # Add schema fields to prompt if output_type specified
            if self.output_type:
                enhanced_prompt = self._build_prompt_with_schema(prompt)
                result = self.agent.run_sync(enhanced_prompt, **kwargs)
            else:
                result = self.agent.run_sync(prompt, **kwargs)

            logger.debug(f"{self.agent_name} completed successfully")

            return ResultWrapper(result, self.output_type)

        except Exception as e:
            logger.error(f"{self.agent_name} failed: {str(e)}")
            import traceback

            logger.error(f"Traceback:\n{traceback.format_exc()}")
            raise

    async def run_async(self, prompt: str, **kwargs) -> Any:
        """
        Run agent asynchronously with structured output parsing.

        Args:
            prompt: User message/task description
            **kwargs: Additional context passed to agent

        Returns:
            ResultWrapper with .data attribute containing structured output

        Raises:
            ValueError: If structured output cannot be parsed
        """
        try:
            logger.debug(f"{self.agent_name} (async) processing: {prompt[:100]}...")

            if self.output_type:
                enhanced_prompt = self._build_prompt_with_schema(prompt)
                result = await self.agent.run(enhanced_prompt, **kwargs)
            else:
                result = await self.agent.run(prompt, **kwargs)

            logger.debug(f"{self.agent_name} (async) completed successfully")

            return ResultWrapper(result, self.output_type)

        except Exception as e:
            logger.error(f"{self.agent_name} (async) failed: {str(e)}")
            import traceback

            logger.error(f"Traceback:\n{traceback.format_exc()}")
            raise

    def _build_prompt_with_schema(self, prompt: str) -> str:
        """
        Build enhanced prompt with schema field descriptions.

        Args:
            prompt: Original user prompt

        Returns:
            Enhanced prompt with schema details

        Raises:
            ValueError: If called when output_type is None
        """
        # Type guard: this method should only be called when output_type is not None
        if self.output_type is None:
            raise ValueError(
                "_build_prompt_with_schema called but output_type is None. "
                "This is a programming error - method should only be called when output_type is set."
            )

        schema = self.output_type.model_json_schema()
        fields_desc = []

        if "properties" in schema:
            for field_name, field_info in schema["properties"].items():
                field_type = field_info.get("type", "string")
                field_desc = field_info.get("description", "")
                required = field_name in schema.get("required", [])
                req_marker = " (required)" if required else " (optional)"

                # Handle array types
                if field_type == "array":
                    items = field_info.get("items", {})
                    items_type = items.get("type", "any")
                    field_type = f"array of {items_type}"

                fields_desc.append(f"- **{field_name}**: {field_type}{req_marker} - {field_desc}")

        enhanced_prompt = f"""{prompt}

## REQUIRED OUTPUT FORMAT

Return a JSON object with these fields:
{chr(10).join(fields_desc)}

**IMPORTANT**:
- Respond in ENGLISH
- Return ONLY the JSON object (no markdown, no explanation)
- Use correct JSON types (true/false for booleans, numbers for numbers)
- Use empty lists [] or objects {{}} instead of null where appropriate
"""
        return enhanced_prompt


class ResultWrapper:
    """Wrapper for agent results with structured output parsing."""

    def __init__(self, agent_result: Any, output_type: type[BaseModel] | None):
        """
        Parse agent result into structured output.

        Args:
            agent_result: Raw result from Pydantic AI agent
            output_type: Expected Pydantic model class

        Raises:
            ValueError: If JSON parsing fails
        """
        self._result = agent_result

        # Extract raw data from result
        if hasattr(agent_result, "output"):
            raw_data = agent_result.output
        elif hasattr(agent_result, "data"):
            raw_data = agent_result.data
        else:
            raw_data = str(agent_result)

        # If output_type specified, parse JSON response
        if output_type:
            try:
                json_data = self._extract_json(raw_data)
                self.data = output_type(**json_data)
            except (json.JSONDecodeError, TypeError, ValueError) as e:
                logger.error(f"Failed to parse structured output: {e}")
                logger.error(f"Raw response: {str(raw_data)[:500]}")
                raise ValueError(
                    f"Could not parse structured output from {output_type.__name__}: {e}"
                )
        else:
            self.data = raw_data

    def _extract_json(self, raw_data: Any) -> dict:
        """
        Extract JSON object from potentially messy LLM response.

        Handles:
        - Markdown code blocks with triple backticks
        - Text before/after JSON
        - Nested JSON strings

        Args:
            raw_data: Raw LLM response

        Returns:
            Parsed JSON dict

        Raises:
            json.JSONDecodeError: If no valid JSON found
        """
        if not isinstance(raw_data, str):
            return raw_data

        json_str = raw_data.strip()

        # Remove markdown code blocks (three backticks: ```)
        backticks = "```"
        if backticks in json_str:
            parts = json_str.split(backticks)
            for part in parts:
                clean_part = part.strip()
                if clean_part.startswith("json"):
                    json_str = clean_part.replace("json", "", 1).strip()
                    break
                elif clean_part.startswith("{"):
                    json_str = clean_part
                    break

        # Find JSON object boundaries
        if not json_str.startswith("{"):
            start_idx = json_str.find("{")
            if start_idx != -1:
                json_str = json_str[start_idx:]
            else:
                raise json.JSONDecodeError("No JSON object found", json_str, 0)

        if not json_str.endswith("}"):
            end_idx = json_str.rfind("}")
            if end_idx != -1:
                json_str = json_str[: end_idx + 1]
            else:
                raise json.JSONDecodeError("No closing brace found", json_str, len(json_str))

        # Parse JSON
        return json.loads(json_str)
