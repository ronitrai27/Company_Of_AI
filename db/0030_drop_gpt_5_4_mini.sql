-- GPT-5.4 mini is no longer offered. Agents that had it go back to the default model.

UPDATE agents SET role_config = role_config - 'model' WHERE role_config->>'model' = 'gpt-5.4-mini';
