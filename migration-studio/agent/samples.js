const samples = {
  "customer": {
    "name": "Customer service request migration",
    "old_spec": {
      "openapi": "3.0.3",
      "info": {
        "title": "Customer API",
        "version": "1.0"
      },
      "paths": {
        "/customers": {
          "post": {
            "operationId": "createCustomer",
            "requestBody": {
              "required": true,
              "content": {
                "application/json": {
                  "schema": {
                    "type": "object",
                    "required": [
                      "user_id"
                    ],
                    "properties": {
                      "user_id": {
                        "type": "string"
                      }
                    }
                  }
                }
              }
            },
            "responses": {
              "200": {
                "description": "Customer created",
                "content": {
                  "application/json": {
                    "schema": {
                      "type": "object",
                      "properties": {
                        "customer_id": {
                          "type": "string"
                        },
                        "status": {
                          "type": "string"
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    },
    "new_spec": {
      "openapi": "3.0.3",
      "info": {
        "title": "Customer API",
        "version": "2.0"
      },
      "paths": {
        "/customers": {
          "post": {
            "operationId": "createCustomer",
            "requestBody": {
              "required": true,
              "content": {
                "application/json": {
                  "schema": {
                    "type": "object",
                    "required": [
                      "customer_id"
                    ],
                    "properties": {
                      "customer_id": {
                        "type": "string"
                      }
                    }
                  }
                }
              }
            },
            "responses": {
              "200": {
                "description": "Customer created",
                "content": {
                  "application/json": {
                    "schema": {
                      "type": "object",
                      "properties": {
                        "customer_id": {
                          "type": "string"
                        },
                        "status": {
                          "type": "string"
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    },
    "files": [
      {
        "path": "client.py",
        "content": "\"\"\"Registered synthetic customer API client used for the controlled demo.\"\"\"\nimport httpx\n\nAPI_BASE_URL = \"https://api.example.test\"\n\n\ndef create_customer(user_id):\n    response = httpx.post(\n        f\"{API_BASE_URL}/customers\",\n        json={\"user_id\": user_id},\n    )\n    response.raise_for_status()\n    return response.json()\n"
      }
    ]
  },
  "alias": {
    "name": "local_json_alias",
    "old_spec": {
      "openapi": "3.0.3",
      "info": {
        "title": "Synthetic benchmark API",
        "version": "1"
      },
      "servers": [
        {
          "url": "https://api.example.test"
        }
      ],
      "paths": {
        "/customers": {
          "post": {
            "operationId": "createCustomer",
            "responses": {
              "200": {
                "description": "Synthetic successful response"
              }
            },
            "requestBody": {
              "required": true,
              "content": {
                "application/json": {
                  "schema": {
                    "type": "object",
                    "required": [
                      "user_id"
                    ],
                    "properties": {
                      "user_id": {
                        "type": "string"
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    },
    "new_spec": {
      "openapi": "3.0.3",
      "info": {
        "title": "Synthetic benchmark API",
        "version": "1"
      },
      "servers": [
        {
          "url": "https://api.example.test"
        }
      ],
      "paths": {
        "/customers": {
          "post": {
            "operationId": "createCustomer",
            "responses": {
              "200": {
                "description": "Synthetic successful response"
              }
            },
            "requestBody": {
              "required": true,
              "content": {
                "application/json": {
                  "schema": {
                    "type": "object",
                    "required": [
                      "customer_id"
                    ],
                    "properties": {
                      "customer_id": {
                        "type": "string"
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    },
    "files": [
      {
        "path": "client.py",
        "content": "import httpx\n\ndef create(user_id):\n    payload = {\"user_id\": user_id}\n    return httpx.post(\"https://api.example.test/customers\", json=payload)\n"
      }
    ]
  },
  "orders": {
    "name": "unique_endpoint_method_transport",
    "old_spec": {
      "openapi": "3.0.3",
      "info": {
        "title": "Synthetic benchmark API",
        "version": "1"
      },
      "servers": [
        {
          "url": "https://api.example.test"
        }
      ],
      "paths": {
        "/v1/orders": {
          "get": {
            "operationId": "searchOrders",
            "responses": {
              "200": {
                "description": "Synthetic successful response"
              }
            },
            "parameters": [
              {
                "name": "user_id",
                "in": "query",
                "required": true,
                "schema": {
                  "type": "string"
                }
              }
            ]
          }
        }
      }
    },
    "new_spec": {
      "openapi": "3.0.3",
      "info": {
        "title": "Synthetic benchmark API",
        "version": "1"
      },
      "servers": [
        {
          "url": "https://api.example.test"
        }
      ],
      "paths": {
        "/v2/orders/search": {
          "post": {
            "operationId": "searchOrders",
            "responses": {
              "200": {
                "description": "Synthetic successful response"
              }
            },
            "requestBody": {
              "required": true,
              "content": {
                "application/json": {
                  "schema": {
                    "type": "object",
                    "required": [
                      "user_id"
                    ],
                    "properties": {
                      "user_id": {
                        "type": "string"
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    },
    "files": [
      {
        "path": "client.py",
        "content": "import httpx\n\ndef search(user_id):\n    return httpx.get(\"https://api.example.test/v1/orders\", params={\"user_id\": user_id})\n"
      }
    ]
  },
  "region": {
    "name": "new_required_field_without_value",
    "old_spec": {
      "openapi": "3.0.3",
      "info": {
        "title": "Synthetic benchmark API",
        "version": "1"
      },
      "servers": [
        {
          "url": "https://api.example.test"
        }
      ],
      "paths": {
        "/customers": {
          "post": {
            "operationId": "createCustomer",
            "responses": {
              "200": {
                "description": "Synthetic successful response"
              }
            },
            "requestBody": {
              "required": true,
              "content": {
                "application/json": {
                  "schema": {
                    "type": "object",
                    "required": [
                      "user_id"
                    ],
                    "properties": {
                      "user_id": {
                        "type": "string"
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    },
    "new_spec": {
      "openapi": "3.0.3",
      "info": {
        "title": "Synthetic benchmark API",
        "version": "1"
      },
      "servers": [
        {
          "url": "https://api.example.test"
        }
      ],
      "paths": {
        "/customers": {
          "post": {
            "operationId": "createCustomer",
            "responses": {
              "200": {
                "description": "Synthetic successful response"
              }
            },
            "requestBody": {
              "required": true,
              "content": {
                "application/json": {
                  "schema": {
                    "type": "object",
                    "required": [
                      "user_id",
                      "region"
                    ],
                    "properties": {
                      "user_id": {
                        "type": "string"
                      },
                      "region": {
                        "type": "string"
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    },
    "files": [
      {
        "path": "client.py",
        "content": "import httpx\n\ndef create(user_id):\n    return httpx.post(\"https://api.example.test/customers\", json={\"user_id\": user_id})\n"
      }
    ]
  }
};
