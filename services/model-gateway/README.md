# services/model-gateway - Model gateway

`coworker_model_gateway`: `ModelGateway` (redaction, JSON parsing, contract
validation with one repair attempt, metering) and providers `scripted`
(recorded scenario) and `azure_openai`. `build_gateway(settings)` selects the
provider. See ADR-003 and ADR-005.
