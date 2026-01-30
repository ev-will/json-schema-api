"""
JSON Schema Validator API
Validate JSON data, generate schemas, and check compatibility.
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, Any, List
import json
import re

app = FastAPI(
    title="JSON Schema Validator API",
    description="Validate JSON against schemas, generate schemas from samples, and check compatibility.",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Models ---

class ValidateInput(BaseModel):
    data: Any = Field(..., description="JSON data to validate")
    schema_: dict = Field(..., alias="schema", description="JSON Schema to validate against")

class GenerateSchemaInput(BaseModel):
    data: Any = Field(..., description="Sample JSON data to generate schema from")
    title: Optional[str] = Field(None, description="Title for the generated schema")
    required_all: bool = Field(True, description="Mark all properties as required")

class CompareInput(BaseModel):
    schema1: dict = Field(..., description="First JSON Schema")
    schema2: dict = Field(..., description="Second JSON Schema")


# --- Schema Validation Logic ---

def get_json_type(value: Any) -> str:
    """Get JSON Schema type for a Python value."""
    if value is None:
        return "null"
    elif isinstance(value, bool):
        return "boolean"
    elif isinstance(value, int):
        return "integer"
    elif isinstance(value, float):
        return "number"
    elif isinstance(value, str):
        return "string"
    elif isinstance(value, list):
        return "array"
    elif isinstance(value, dict):
        return "object"
    return "string"


def validate_type(value: Any, expected_type: str) -> bool:
    """Validate a value against an expected JSON Schema type."""
    type_map = {
        "null": lambda v: v is None,
        "boolean": lambda v: isinstance(v, bool),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "string": lambda v: isinstance(v, str),
        "array": lambda v: isinstance(v, list),
        "object": lambda v: isinstance(v, dict),
    }
    
    if expected_type in type_map:
        return type_map[expected_type](value)
    return True


def validate_schema(data: Any, schema: dict, path: str = "$") -> List[dict]:
    """Validate data against a JSON Schema. Returns list of errors."""
    errors = []
    
    # Handle type validation
    if "type" in schema:
        expected_types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        type_valid = any(validate_type(data, t) for t in expected_types)
        if not type_valid:
            actual_type = get_json_type(data)
            errors.append({
                "path": path,
                "message": f"Expected type {schema['type']}, got {actual_type}",
                "keyword": "type"
            })
            return errors  # Type mismatch, skip further validation
    
    # Handle enum
    if "enum" in schema:
        if data not in schema["enum"]:
            errors.append({
                "path": path,
                "message": f"Value must be one of: {schema['enum']}",
                "keyword": "enum"
            })
    
    # Handle const
    if "const" in schema:
        if data != schema["const"]:
            errors.append({
                "path": path,
                "message": f"Value must be: {schema['const']}",
                "keyword": "const"
            })
    
    # String validations
    if isinstance(data, str):
        if "minLength" in schema and len(data) < schema["minLength"]:
            errors.append({
                "path": path,
                "message": f"String length must be >= {schema['minLength']}",
                "keyword": "minLength"
            })
        if "maxLength" in schema and len(data) > schema["maxLength"]:
            errors.append({
                "path": path,
                "message": f"String length must be <= {schema['maxLength']}",
                "keyword": "maxLength"
            })
        if "pattern" in schema:
            if not re.match(schema["pattern"], data):
                errors.append({
                    "path": path,
                    "message": f"String must match pattern: {schema['pattern']}",
                    "keyword": "pattern"
                })
        if "format" in schema:
            # Basic format validation
            fmt = schema["format"]
            valid = True
            if fmt == "email":
                valid = bool(re.match(r'^[^@]+@[^@]+\.[^@]+$', data))
            elif fmt == "uri":
                valid = bool(re.match(r'^https?://', data))
            elif fmt == "date":
                valid = bool(re.match(r'^\d{4}-\d{2}-\d{2}$', data))
            elif fmt == "date-time":
                valid = bool(re.match(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}', data))
            if not valid:
                errors.append({
                    "path": path,
                    "message": f"String must be valid {fmt}",
                    "keyword": "format"
                })
    
    # Number validations
    if isinstance(data, (int, float)) and not isinstance(data, bool):
        if "minimum" in schema and data < schema["minimum"]:
            errors.append({
                "path": path,
                "message": f"Value must be >= {schema['minimum']}",
                "keyword": "minimum"
            })
        if "maximum" in schema and data > schema["maximum"]:
            errors.append({
                "path": path,
                "message": f"Value must be <= {schema['maximum']}",
                "keyword": "maximum"
            })
        if "exclusiveMinimum" in schema and data <= schema["exclusiveMinimum"]:
            errors.append({
                "path": path,
                "message": f"Value must be > {schema['exclusiveMinimum']}",
                "keyword": "exclusiveMinimum"
            })
        if "exclusiveMaximum" in schema and data >= schema["exclusiveMaximum"]:
            errors.append({
                "path": path,
                "message": f"Value must be < {schema['exclusiveMaximum']}",
                "keyword": "exclusiveMaximum"
            })
        if "multipleOf" in schema and data % schema["multipleOf"] != 0:
            errors.append({
                "path": path,
                "message": f"Value must be multiple of {schema['multipleOf']}",
                "keyword": "multipleOf"
            })
    
    # Array validations
    if isinstance(data, list):
        if "minItems" in schema and len(data) < schema["minItems"]:
            errors.append({
                "path": path,
                "message": f"Array must have >= {schema['minItems']} items",
                "keyword": "minItems"
            })
        if "maxItems" in schema and len(data) > schema["maxItems"]:
            errors.append({
                "path": path,
                "message": f"Array must have <= {schema['maxItems']} items",
                "keyword": "maxItems"
            })
        if "uniqueItems" in schema and schema["uniqueItems"]:
            try:
                seen = []
                for item in data:
                    item_str = json.dumps(item, sort_keys=True)
                    if item_str in seen:
                        errors.append({
                            "path": path,
                            "message": "Array items must be unique",
                            "keyword": "uniqueItems"
                        })
                        break
                    seen.append(item_str)
            except:
                pass
        
        # Validate items
        if "items" in schema:
            items_schema = schema["items"]
            for i, item in enumerate(data):
                item_path = f"{path}[{i}]"
                errors.extend(validate_schema(item, items_schema, item_path))
    
    # Object validations
    if isinstance(data, dict):
        if "minProperties" in schema and len(data) < schema["minProperties"]:
            errors.append({
                "path": path,
                "message": f"Object must have >= {schema['minProperties']} properties",
                "keyword": "minProperties"
            })
        if "maxProperties" in schema and len(data) > schema["maxProperties"]:
            errors.append({
                "path": path,
                "message": f"Object must have <= {schema['maxProperties']} properties",
                "keyword": "maxProperties"
            })
        
        # Check required properties
        if "required" in schema:
            for req_prop in schema["required"]:
                if req_prop not in data:
                    errors.append({
                        "path": f"{path}.{req_prop}",
                        "message": f"Required property '{req_prop}' is missing",
                        "keyword": "required"
                    })
        
        # Validate properties
        if "properties" in schema:
            for prop_name, prop_schema in schema["properties"].items():
                if prop_name in data:
                    prop_path = f"{path}.{prop_name}"
                    errors.extend(validate_schema(data[prop_name], prop_schema, prop_path))
        
        # Check additionalProperties
        if "additionalProperties" in schema:
            allowed_props = set(schema.get("properties", {}).keys())
            for prop_name in data.keys():
                if prop_name not in allowed_props:
                    if schema["additionalProperties"] is False:
                        errors.append({
                            "path": f"{path}.{prop_name}",
                            "message": f"Additional property '{prop_name}' is not allowed",
                            "keyword": "additionalProperties"
                        })
                    elif isinstance(schema["additionalProperties"], dict):
                        prop_path = f"{path}.{prop_name}"
                        errors.extend(validate_schema(data[prop_name], schema["additionalProperties"], prop_path))
    
    return errors


def generate_schema_from_data(data: Any, title: str = None, required_all: bool = True) -> dict:
    """Generate a JSON Schema from sample data."""
    schema = {}
    
    if title:
        schema["title"] = title
    
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    
    def infer_schema(value: Any) -> dict:
        if value is None:
            return {"type": "null"}
        elif isinstance(value, bool):
            return {"type": "boolean"}
        elif isinstance(value, int):
            return {"type": "integer"}
        elif isinstance(value, float):
            return {"type": "number"}
        elif isinstance(value, str):
            s = {"type": "string"}
            # Detect common formats
            if re.match(r'^[^@]+@[^@]+\.[^@]+$', value):
                s["format"] = "email"
            elif re.match(r'^https?://', value):
                s["format"] = "uri"
            elif re.match(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}', value):
                s["format"] = "date-time"
            elif re.match(r'^\d{4}-\d{2}-\d{2}$', value):
                s["format"] = "date"
            return s
        elif isinstance(value, list):
            s = {"type": "array"}
            if value:
                # Use first item as template
                s["items"] = infer_schema(value[0])
            return s
        elif isinstance(value, dict):
            s = {"type": "object", "properties": {}}
            for k, v in value.items():
                s["properties"][k] = infer_schema(v)
            if required_all and value:
                s["required"] = list(value.keys())
            return s
        return {"type": "string"}
    
    inferred = infer_schema(data)
    schema.update(inferred)
    
    return schema


def compare_schemas(schema1: dict, schema2: dict) -> dict:
    """Compare two JSON Schemas and report differences."""
    differences = []
    
    def compare(s1: Any, s2: Any, path: str = "$"):
        if type(s1) != type(s2):
            differences.append({
                "path": path,
                "type": "type_mismatch",
                "schema1": str(type(s1).__name__),
                "schema2": str(type(s2).__name__)
            })
            return
        
        if isinstance(s1, dict):
            all_keys = set(s1.keys()) | set(s2.keys())
            for key in all_keys:
                if key not in s1:
                    differences.append({
                        "path": f"{path}.{key}",
                        "type": "missing_in_schema1",
                        "schema2_value": s2[key]
                    })
                elif key not in s2:
                    differences.append({
                        "path": f"{path}.{key}",
                        "type": "missing_in_schema2",
                        "schema1_value": s1[key]
                    })
                else:
                    compare(s1[key], s2[key], f"{path}.{key}")
        
        elif isinstance(s1, list):
            if len(s1) != len(s2):
                differences.append({
                    "path": path,
                    "type": "array_length_mismatch",
                    "schema1_length": len(s1),
                    "schema2_length": len(s2)
                })
            else:
                for i, (v1, v2) in enumerate(zip(s1, s2)):
                    compare(v1, v2, f"{path}[{i}]")
        
        elif s1 != s2:
            differences.append({
                "path": path,
                "type": "value_mismatch",
                "schema1_value": s1,
                "schema2_value": s2
            })
    
    compare(schema1, schema2)
    
    return {
        "identical": len(differences) == 0,
        "difference_count": len(differences),
        "differences": differences
    }


# --- Endpoints ---

@app.get("/")
def root():
    return {
        "name": "JSON Schema Validator API",
        "version": "1.0.0",
        "endpoints": [
            "POST /validate - Validate JSON data against a schema",
            "POST /generate - Generate schema from sample JSON",
            "POST /compare - Compare two schemas for differences"
        ]
    }


@app.post("/validate")
def validate_endpoint(input: ValidateInput):
    """Validate JSON data against a JSON Schema."""
    try:
        errors = validate_schema(input.data, input.schema_)
        
        return {
            "valid": len(errors) == 0,
            "error_count": len(errors),
            "errors": errors
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Validation error: {str(e)}")


@app.post("/generate")
def generate_endpoint(input: GenerateSchemaInput):
    """Generate a JSON Schema from sample data."""
    try:
        schema = generate_schema_from_data(
            input.data, 
            title=input.title,
            required_all=input.required_all
        )
        
        return {
            "schema": schema,
            "schema_json": json.dumps(schema, indent=2)
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Generation error: {str(e)}")


@app.post("/compare")
def compare_endpoint(input: CompareInput):
    """Compare two JSON Schemas."""
    try:
        result = compare_schemas(input.schema1, input.schema2)
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Comparison error: {str(e)}")


@app.get("/health")
def health_check():
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
