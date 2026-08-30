"""The curated skill knowledge graph and the role requirement matrix.

This module is plain data on purpose. Prerequisite ordering, difficulty and
target proficiencies are editorial decisions that must be stable and auditable,
so they live in the database rather than being re-derived by an LLM per request.

Each skill declares:
    id, name, category, description, difficulty (1-5), hours, topics, aliases,
    prerequisites (skill ids), related (skill ids)

`aliases` power deterministic keyword matching for job descriptions and for
free-text onboarding, so they should include the phrases people actually write.
"""

from __future__ import annotations

SKILLS: list[dict] = [
    # ---------------------------------------------------------------- core
    {
        "id": "python",
        "name": "Python Programming",
        "category": "Programming",
        "description": (
            "Core Python: data structures, control flow, functions, classes, "
            "modules, virtual environments and the standard library."
        ),
        "difficulty": 1,
        "hours": 25,
        "topics": ["Syntax & data types", "Functions & scope", "OOP", "Error handling", "Modules"],
        "aliases": ["python", "python3", "py"],
        "prerequisites": [],
        "related": ["testing", "git"],
    },
    {
        "id": "git",
        "name": "Git & Version Control",
        "category": "Engineering Practice",
        "description": (
            "Branching, merging, pull requests and collaborative workflows that "
            "every engineering team expects by default."
        ),
        "difficulty": 1,
        "hours": 8,
        "topics": ["Commits & branches", "Merging & rebasing", "Pull requests", "Remotes"],
        "aliases": ["git", "github", "version control", "gitlab"],
        "prerequisites": [],
        "related": ["testing"],
    },
    {
        "id": "sql",
        "name": "SQL & Databases",
        "category": "Data",
        "description": (
            "Querying relational data: joins, aggregation, window functions and "
            "schema basics."
        ),
        "difficulty": 2,
        "hours": 18,
        "topics": ["SELECT & filtering", "Joins", "Aggregation", "Window functions", "Indexes"],
        "aliases": ["sql", "postgres", "postgresql", "mysql", "database", "databases"],
        "prerequisites": [],
        "related": ["data-manipulation", "data-engineering"],
    },
    {
        "id": "statistics",
        "name": "Statistics & Probability",
        "category": "Mathematics",
        "description": (
            "Distributions, sampling, hypothesis testing and the probability "
            "intuition that underpins every model evaluation decision."
        ),
        "difficulty": 2,
        "hours": 22,
        "topics": [
            "Descriptive statistics",
            "Probability distributions",
            "Hypothesis testing",
            "Bayes rule",
            "Sampling & bias",
        ],
        "aliases": ["statistics", "stats", "probability", "statistical"],
        "prerequisites": [],
        "related": ["linear-algebra", "model-evaluation"],
    },
    {
        "id": "linear-algebra",
        "name": "Linear Algebra",
        "category": "Mathematics",
        "description": (
            "Vectors, matrices, dot products, norms and decompositions - the "
            "language every neural network is written in."
        ),
        "difficulty": 2,
        "hours": 20,
        "topics": [
            "Vectors & matrices",
            "Matrix multiplication",
            "Norms & distance",
            "Eigenvalues",
            "Vector spaces",
        ],
        "aliases": ["linear algebra", "matrices", "vectors"],
        "prerequisites": [],
        "related": ["statistics", "calculus"],
    },
    {
        "id": "calculus",
        "name": "Calculus & Optimization",
        "category": "Mathematics",
        "description": (
            "Derivatives, gradients, chain rule and convex optimization - the "
            "machinery behind gradient-based training."
        ),
        "difficulty": 3,
        "hours": 18,
        "topics": ["Derivatives", "Partial derivatives", "Chain rule", "Gradients", "Convexity"],
        "aliases": ["calculus", "optimization", "gradients", "derivatives"],
        "prerequisites": ["linear-algebra"],
        "related": ["backpropagation"],
    },
    {
        "id": "data-manipulation",
        "name": "Data Manipulation (NumPy & pandas)",
        "category": "Data",
        "description": (
            "Loading, cleaning, reshaping and aggregating real datasets with "
            "NumPy arrays and pandas DataFrames."
        ),
        "difficulty": 2,
        "hours": 20,
        "topics": [
            "NumPy arrays",
            "DataFrame indexing",
            "GroupBy & aggregation",
            "Joins & reshaping",
            "Missing data",
        ],
        "aliases": ["pandas", "numpy", "data manipulation", "data wrangling", "dataframes"],
        "prerequisites": ["python"],
        "related": ["data-visualization", "feature-engineering"],
    },
    {
        "id": "data-visualization",
        "name": "Data Visualization",
        "category": "Data",
        "description": (
            "Communicating findings with matplotlib, seaborn and plotting "
            "conventions that survive review."
        ),
        "difficulty": 2,
        "hours": 12,
        "topics": ["Chart selection", "matplotlib basics", "Seaborn", "Storytelling with data"],
        "aliases": ["data visualization", "matplotlib", "seaborn", "plotting", "dataviz"],
        "prerequisites": ["data-manipulation"],
        "related": ["statistics"],
    },
    # ------------------------------------------------------- machine learning
    {
        "id": "ml-foundations",
        "name": "Machine Learning Foundations",
        "category": "Machine Learning",
        "description": (
            "The supervised learning workflow: train/test splits, bias-variance, "
            "overfitting, regularisation and the scikit-learn API."
        ),
        "difficulty": 3,
        "hours": 30,
        "topics": [
            "Supervised vs unsupervised",
            "Train/test split",
            "Bias-variance tradeoff",
            "Overfitting & regularisation",
            "scikit-learn workflow",
        ],
        "aliases": ["machine learning", "ml", "scikit-learn", "sklearn", "supervised learning"],
        "prerequisites": ["python", "statistics", "data-manipulation"],
        "related": ["feature-engineering", "model-evaluation"],
    },
    {
        "id": "regression",
        "name": "Regression Models",
        "category": "Machine Learning",
        "description": (
            "Linear and regularised regression, residual analysis and when a "
            "continuous target is the right framing."
        ),
        "difficulty": 3,
        "hours": 14,
        "topics": ["Linear regression", "Ridge & Lasso", "Residuals", "Multicollinearity"],
        "aliases": ["regression", "linear regression", "ridge", "lasso"],
        "prerequisites": ["ml-foundations", "linear-algebra"],
        "related": ["model-evaluation"],
    },
    {
        "id": "classification",
        "name": "Classification Models",
        "category": "Machine Learning",
        "description": (
            "Logistic regression, trees, ensembles and the decision-boundary "
            "intuition behind them."
        ),
        "difficulty": 3,
        "hours": 16,
        "topics": [
            "Logistic regression",
            "Decision trees",
            "Random forests",
            "Gradient boosting",
            "Class imbalance",
        ],
        "aliases": ["classification", "logistic regression", "random forest", "xgboost", "boosting"],
        "prerequisites": ["ml-foundations"],
        "related": ["model-evaluation"],
    },
    {
        "id": "model-evaluation",
        "name": "Model Evaluation & Validation",
        "category": "Machine Learning",
        "description": (
            "Cross-validation, metric selection, leakage detection and error "
            "analysis - the skill that separates a demo from a shippable model."
        ),
        "difficulty": 3,
        "hours": 14,
        "topics": [
            "Cross-validation",
            "Precision/recall/F1",
            "ROC & AUC",
            "Data leakage",
            "Error analysis",
        ],
        "aliases": ["model evaluation", "cross validation", "metrics", "validation", "auc"],
        "prerequisites": ["classification", "regression"],
        "related": ["experiment-tracking", "llm-evaluation"],
    },
    {
        "id": "feature-engineering",
        "name": "Feature Engineering",
        "category": "Machine Learning",
        "description": (
            "Encoding, scaling, feature selection and leakage-safe pipelines."
        ),
        "difficulty": 3,
        "hours": 12,
        "topics": ["Encoding categoricals", "Scaling", "Feature selection", "Pipelines"],
        "aliases": ["feature engineering", "feature selection", "preprocessing"],
        "prerequisites": ["ml-foundations", "data-manipulation"],
        "related": ["model-evaluation"],
    },
    {
        "id": "unsupervised-learning",
        "name": "Clustering & Dimensionality Reduction",
        "category": "Machine Learning",
        "description": "k-means, hierarchical clustering, PCA and embedding-space intuition.",
        "difficulty": 3,
        "hours": 12,
        "topics": ["k-means", "Hierarchical clustering", "PCA", "t-SNE / UMAP"],
        "aliases": ["clustering", "unsupervised", "pca", "k-means", "dimensionality reduction"],
        "prerequisites": ["ml-foundations", "linear-algebra"],
        "related": ["embeddings"],
    },
    {
        "id": "experiment-tracking",
        "name": "Experiment Tracking",
        "category": "Engineering Practice",
        "description": (
            "Versioning datasets, parameters and metrics so results are "
            "reproducible and comparable."
        ),
        "difficulty": 2,
        "hours": 8,
        "topics": ["Run tracking", "Metric logging", "Artifact versioning", "Reproducibility"],
        "aliases": ["mlflow", "weights and biases", "wandb", "experiment tracking"],
        "prerequisites": ["ml-foundations"],
        "related": ["mlops"],
    },
    # ---------------------------------------------------------- deep learning
    {
        "id": "neural-networks",
        "name": "Neural Networks",
        "category": "Deep Learning",
        "description": (
            "Perceptrons, activation functions, layers and loss functions - how "
            "a network turns inputs into predictions."
        ),
        "difficulty": 3,
        "hours": 20,
        "topics": [
            "Perceptron & layers",
            "Activation functions",
            "Loss functions",
            "Forward pass",
            "Initialisation",
        ],
        "aliases": ["neural networks", "deep learning", "mlp", "neural nets"],
        "prerequisites": ["ml-foundations", "linear-algebra", "calculus"],
        "related": ["backpropagation"],
    },
    {
        "id": "backpropagation",
        "name": "Backpropagation & Gradient Descent",
        "category": "Deep Learning",
        "description": (
            "How gradients flow backwards through a network, and the optimiser "
            "behaviours (learning rate, momentum, Adam) that make training work."
        ),
        "difficulty": 4,
        "hours": 16,
        "topics": [
            "Chain rule through layers",
            "Gradient descent variants",
            "Learning rate",
            "Vanishing/exploding gradients",
            "Optimisers (SGD, Adam)",
        ],
        "aliases": ["backpropagation", "backprop", "gradient descent", "optimizers"],
        "prerequisites": ["neural-networks", "calculus"],
        "related": ["pytorch"],
    },
    {
        "id": "pytorch",
        "name": "PyTorch",
        "category": "Deep Learning",
        "description": (
            "Tensors, autograd, nn.Module, DataLoaders and the training loop you "
            "will write a hundred times."
        ),
        "difficulty": 3,
        "hours": 22,
        "topics": ["Tensors & autograd", "nn.Module", "DataLoader", "Training loop", "GPU usage"],
        "aliases": ["pytorch", "torch", "tensorflow", "keras", "deep learning framework"],
        "prerequisites": ["neural-networks"],
        "related": ["backpropagation", "fine-tuning"],
    },
    {
        "id": "cnn",
        "name": "Convolutional Neural Networks",
        "category": "Deep Learning",
        "description": (
            "Convolutions, pooling, modern vision architectures and transfer "
            "learning for image tasks."
        ),
        "difficulty": 4,
        "hours": 16,
        "topics": ["Convolution & filters", "Pooling", "Architectures (ResNet)", "Transfer learning"],
        "aliases": ["cnn", "convolutional", "computer vision", "resnet", "image classification"],
        "prerequisites": ["backpropagation", "pytorch"],
        "related": ["transformers"],
    },
    {
        "id": "sequence-models",
        "name": "Sequence Models & Attention",
        "category": "Deep Learning",
        "description": (
            "RNNs, LSTMs and the attention mechanism that replaced them - the "
            "direct on-ramp to transformers."
        ),
        "difficulty": 4,
        "hours": 16,
        "topics": ["RNN & LSTM", "Sequence-to-sequence", "Attention mechanism", "Positional context"],
        "aliases": ["rnn", "lstm", "sequence models", "attention", "seq2seq"],
        "prerequisites": ["backpropagation", "pytorch"],
        "related": ["transformers", "nlp"],
    },
    # ------------------------------------------------------------------- nlp
    {
        "id": "nlp",
        "name": "NLP Foundations",
        "category": "NLP",
        "description": (
            "Tokenisation, text normalisation, bag-of-words, TF-IDF and classic "
            "text classification."
        ),
        "difficulty": 3,
        "hours": 16,
        "topics": ["Tokenisation", "TF-IDF", "Text classification", "Named entity recognition"],
        "aliases": ["nlp", "natural language processing", "text mining", "spacy", "nltk"],
        "prerequisites": ["ml-foundations", "python"],
        "related": ["embeddings", "transformers"],
    },
    {
        "id": "embeddings",
        "name": "Embeddings & Vector Representations",
        "category": "Generative AI",
        "description": (
            "Dense vector representations, cosine similarity, embedding models "
            "and semantic search fundamentals."
        ),
        "difficulty": 3,
        "hours": 12,
        "topics": [
            "Word & sentence embeddings",
            "Cosine similarity",
            "Embedding models",
            "Semantic search",
            "Chunking strategies",
        ],
        "aliases": ["embeddings", "word2vec", "sentence transformers", "semantic search", "vectors"],
        "prerequisites": ["nlp", "neural-networks"],
        "related": ["vector-databases", "rag"],
    },
    {
        "id": "transformers",
        "name": "Transformer Architecture",
        "category": "Deep Learning",
        "description": (
            "Self-attention, multi-head attention, positional encoding and the "
            "encoder/decoder designs behind every modern language model."
        ),
        "difficulty": 4,
        "hours": 20,
        "topics": [
            "Self-attention",
            "Multi-head attention",
            "Positional encoding",
            "Encoder vs decoder",
            "Pretraining objectives",
        ],
        "aliases": ["transformers", "attention is all you need", "bert", "gpt architecture"],
        "prerequisites": ["sequence-models", "nlp"],
        "related": ["llm", "fine-tuning"],
    },
    # ----------------------------------------------------------- generative ai
    {
        "id": "llm",
        "name": "Large Language Models",
        "category": "Generative AI",
        "description": (
            "How LLMs are trained and served: tokens, context windows, sampling, "
            "instruction tuning and the practical limits of the models."
        ),
        "difficulty": 4,
        "hours": 18,
        "topics": [
            "Tokens & context windows",
            "Sampling & temperature",
            "Instruction tuning & RLHF",
            "Hallucination & limits",
            "Model selection",
        ],
        "aliases": ["llm", "large language models", "gpt", "claude", "generative ai", "genai"],
        "prerequisites": ["transformers"],
        "related": ["prompt-engineering", "rag", "ai-agents"],
    },
    {
        "id": "prompt-engineering",
        "name": "Prompt Engineering",
        "category": "Generative AI",
        "description": (
            "Reliable prompting: structured output, few-shot examples, decomposition "
            "and evaluation-driven iteration."
        ),
        "difficulty": 2,
        "hours": 10,
        "topics": [
            "Instruction design",
            "Few-shot prompting",
            "Structured JSON output",
            "Chain-of-thought & decomposition",
            "Prompt evaluation",
        ],
        "aliases": ["prompt engineering", "prompting", "prompt design"],
        "prerequisites": ["llm"],
        "related": ["ai-agents", "rag"],
    },
    {
        "id": "vector-databases",
        "name": "Vector Databases",
        "category": "Generative AI",
        "description": (
            "Storing and querying embeddings at scale: indexes, ANN search, "
            "metadata filtering and hybrid retrieval."
        ),
        "difficulty": 3,
        "hours": 10,
        "topics": ["ANN indexes", "Hybrid search", "Metadata filtering", "Index tuning"],
        "aliases": ["vector database", "pinecone", "chroma", "weaviate", "faiss", "qdrant", "pgvector"],
        "prerequisites": ["embeddings"],
        "related": ["rag"],
    },
    {
        "id": "rag",
        "name": "Retrieval-Augmented Generation",
        "category": "Generative AI",
        "description": (
            "Grounding an LLM in your own data: chunking, retrieval, reranking, "
            "context assembly and citation."
        ),
        "difficulty": 4,
        "hours": 18,
        "topics": [
            "Chunking strategies",
            "Retrieval & reranking",
            "Context assembly",
            "Grounding & citations",
            "RAG evaluation",
        ],
        "aliases": ["rag", "retrieval augmented generation", "retrieval", "langchain", "llamaindex"],
        "prerequisites": ["vector-databases", "prompt-engineering"],
        "related": ["llm-evaluation", "ai-agents"],
    },
    {
        "id": "ai-agents",
        "name": "AI Agents & Tool Use",
        "category": "Generative AI",
        "description": (
            "Function calling, agent loops, planning, memory and the failure "
            "modes that make agents hard in production."
        ),
        "difficulty": 4,
        "hours": 16,
        "topics": [
            "Function/tool calling",
            "Agent loop design",
            "Planning & decomposition",
            "Memory",
            "Failure handling",
        ],
        "aliases": [
            "ai agents",
            "ai agent",
            "agents",
            "tool use",
            "function calling",
            "agentic",
            "mcp",
        ],
        "prerequisites": ["prompt-engineering", "llm"],
        "related": ["rag", "llm-evaluation"],
    },
    {
        "id": "fine-tuning",
        "name": "Fine-tuning & PEFT",
        "category": "Generative AI",
        "description": (
            "When to fine-tune instead of prompt, plus LoRA/QLoRA, dataset "
            "construction and evaluation of a tuned model."
        ),
        "difficulty": 4,
        "hours": 16,
        "topics": ["Fine-tune vs prompt", "LoRA & QLoRA", "Dataset construction", "Tuned-model eval"],
        "aliases": ["fine-tuning", "finetuning", "fine tuning", "lora", "peft", "qlora"],
        "prerequisites": ["transformers", "pytorch"],
        "related": ["llm-evaluation"],
    },
    {
        "id": "llm-evaluation",
        "name": "LLM Evaluation & Guardrails",
        "category": "Generative AI",
        "description": (
            "Building eval sets, LLM-as-judge, regression testing, and guardrails "
            "for safety and cost."
        ),
        "difficulty": 4,
        "hours": 12,
        "topics": [
            "Eval set design",
            "LLM-as-judge",
            "Regression testing",
            "Guardrails",
            "Cost & latency budgets",
        ],
        "aliases": ["llm evaluation", "evals", "guardrails", "llm testing"],
        "prerequisites": ["llm", "model-evaluation"],
        "related": ["responsible-ai"],
    },
    {
        "id": "responsible-ai",
        "name": "Responsible AI",
        "category": "Generative AI",
        "description": (
            "Bias, fairness, privacy, transparency and the practical review "
            "process teams use before shipping a model."
        ),
        "difficulty": 2,
        "hours": 8,
        "topics": ["Bias & fairness", "Privacy", "Transparency", "Risk review"],
        "aliases": ["responsible ai", "ai ethics", "fairness", "ai safety", "bias"],
        "prerequisites": ["ml-foundations"],
        "related": ["llm-evaluation"],
    },
    # ------------------------------------------------------------- deployment
    {
        "id": "apis",
        "name": "API Development (FastAPI)",
        "category": "Deployment",
        "description": (
            "Designing and building HTTP APIs with FastAPI: routing, validation, "
            "async handlers, auth and OpenAPI docs."
        ),
        "difficulty": 2,
        "hours": 16,
        "topics": ["REST design", "Pydantic validation", "Async endpoints", "Auth", "OpenAPI"],
        "aliases": ["fastapi", "api", "rest api", "flask", "backend", "apis"],
        "prerequisites": ["python"],
        "related": ["docker", "testing"],
    },
    {
        "id": "docker",
        "name": "Docker & Containers",
        "category": "Deployment",
        "description": (
            "Packaging an application and its dependencies into reproducible "
            "images, with compose for local multi-service work."
        ),
        "difficulty": 3,
        "hours": 12,
        "topics": ["Images & layers", "Dockerfile", "Volumes & networking", "docker compose"],
        # Kubernetes is deliberately NOT an alias: the catalog has no
        # orchestration content, so claiming it would overstate coverage.
        "aliases": ["docker", "containers", "containerization", "docker compose"],
        "prerequisites": ["apis"],
        "related": ["cloud"],
    },
    {
        "id": "cloud",
        "name": "Cloud Deployment",
        "category": "Deployment",
        "description": (
            "Shipping a containerised service to a cloud provider with managed "
            "compute, storage, secrets and observability."
        ),
        "difficulty": 3,
        "hours": 16,
        "topics": ["Compute services", "Managed storage", "Secrets & config", "Monitoring", "Cost"],
        "aliases": [
            "aws",
            "azure",
            "gcp",
            "cloud",
            "ec2",
            "lambda",
            "sagemaker",
            "cloud deployment",
            "deployment",
            "deploy",
        ],
        "prerequisites": ["docker"],
        "related": ["mlops"],
    },
    {
        "id": "mlops",
        "name": "MLOps & Model Serving",
        "category": "Deployment",
        "description": (
            "Serving models behind an API, versioning, monitoring drift and "
            "automating retraining."
        ),
        "difficulty": 4,
        "hours": 18,
        "topics": ["Model serving", "CI/CD for ML", "Monitoring & drift", "Model registry"],
        "aliases": ["mlops", "model serving", "model deployment", "ci/cd", "llmops"],
        "prerequisites": ["cloud", "model-evaluation"],
        "related": ["experiment-tracking", "system-design"],
    },
    {
        "id": "testing",
        "name": "Testing & Code Quality",
        "category": "Engineering Practice",
        "description": (
            "Unit tests, fixtures, mocking and the review habits that keep an "
            "AI codebase maintainable."
        ),
        "difficulty": 2,
        "hours": 10,
        "topics": ["pytest basics", "Fixtures", "Mocking", "Coverage & linting"],
        "aliases": ["testing", "pytest", "unit tests", "code quality", "tdd"],
        "prerequisites": ["python"],
        "related": ["apis"],
    },
    {
        "id": "data-engineering",
        "name": "Data Pipelines",
        "category": "Data",
        "description": "Batch and streaming ingestion, transformation and orchestration.",
        "difficulty": 3,
        "hours": 16,
        "topics": ["ETL vs ELT", "Orchestration", "Data quality", "Warehouse modelling"],
        "aliases": ["data engineering", "etl", "airflow", "data pipelines", "spark", "dbt"],
        "prerequisites": ["sql", "python"],
        "related": ["cloud"],
    },
    {
        "id": "system-design",
        "name": "AI System Design",
        "category": "Deployment",
        "description": (
            "Designing end-to-end AI systems: latency budgets, caching, fallback "
            "behaviour, cost control and evaluation in production."
        ),
        "difficulty": 4,
        "hours": 14,
        "topics": ["Latency & caching", "Fallback design", "Cost control", "Scaling", "Observability"],
        "aliases": ["system design", "ai system design", "system architecture", "scalability"],
        "prerequisites": ["mlops", "apis"],
        "related": ["rag", "ai-agents"],
    },
]


# ---------------------------------------------------------------------------
# Roles: the "target state" side of every gap calculation.
# target = proficiency needed (0-100), importance = weight in gap ranking (0-1)
# ---------------------------------------------------------------------------

ROLES: list[dict] = [
    {
        "id": "ai-engineer",
        "title": "AI Engineer",
        "description": (
            "Builds LLM-powered products end to end: retrieval, agents, "
            "evaluation and deployment on top of strong ML fundamentals."
        ),
        "aliases": [
            "ai engineer",
            "ai developer",
            "genai engineer",
            "generative ai engineer",
            "llm engineer",
            "ai application engineer",
        ],
        "skills": [
            ("python", 85, 1.0),
            ("git", 70, 0.5),
            ("data-manipulation", 70, 0.6),
            ("statistics", 60, 0.6),
            ("linear-algebra", 55, 0.5),
            ("calculus", 50, 0.4),
            ("ml-foundations", 75, 0.9),
            ("classification", 65, 0.6),
            ("model-evaluation", 70, 0.8),
            ("neural-networks", 75, 0.9),
            ("backpropagation", 65, 0.7),
            ("pytorch", 70, 0.8),
            ("cnn", 55, 0.5),
            ("nlp", 70, 0.8),
            ("sequence-models", 60, 0.6),
            ("transformers", 80, 1.0),
            ("llm", 85, 1.0),
            ("prompt-engineering", 80, 0.9),
            ("embeddings", 80, 0.9),
            ("vector-databases", 75, 0.85),
            ("rag", 85, 1.0),
            ("ai-agents", 80, 0.95),
            ("llm-evaluation", 70, 0.8),
            ("responsible-ai", 55, 0.4),
            ("apis", 75, 0.85),
            ("docker", 70, 0.8),
            ("cloud", 65, 0.7),
            ("system-design", 60, 0.6),
            ("testing", 60, 0.5),
        ],
    },
    {
        "id": "ml-engineer",
        "title": "Machine Learning Engineer",
        "description": (
            "Trains, evaluates and productionises machine learning models with "
            "an emphasis on reliability and scale."
        ),
        "aliases": ["ml engineer", "machine learning engineer", "mle"],
        "skills": [
            ("python", 85, 1.0),
            ("git", 70, 0.6),
            ("sql", 65, 0.6),
            ("data-manipulation", 80, 0.9),
            ("statistics", 75, 0.85),
            ("linear-algebra", 65, 0.6),
            ("calculus", 60, 0.5),
            ("ml-foundations", 85, 1.0),
            ("regression", 75, 0.7),
            ("classification", 80, 0.85),
            ("feature-engineering", 75, 0.8),
            ("model-evaluation", 85, 1.0),
            ("unsupervised-learning", 60, 0.5),
            ("neural-networks", 70, 0.7),
            ("pytorch", 70, 0.7),
            ("cnn", 55, 0.45),
            ("experiment-tracking", 70, 0.7),
            ("apis", 70, 0.75),
            ("docker", 75, 0.85),
            ("cloud", 70, 0.8),
            ("mlops", 80, 0.95),
            ("testing", 65, 0.6),
            ("system-design", 60, 0.6),
        ],
    },
    {
        "id": "data-scientist",
        "title": "Data Scientist",
        "description": (
            "Turns data into decisions: analysis, statistical rigour, modelling "
            "and communication with stakeholders."
        ),
        "aliases": ["data scientist", "ds", "applied scientist"],
        "skills": [
            ("python", 80, 0.95),
            ("sql", 80, 0.9),
            ("data-manipulation", 85, 1.0),
            ("data-visualization", 80, 0.9),
            ("statistics", 85, 1.0),
            ("linear-algebra", 55, 0.4),
            ("ml-foundations", 80, 0.9),
            ("regression", 75, 0.8),
            ("classification", 75, 0.8),
            ("feature-engineering", 70, 0.7),
            ("model-evaluation", 80, 0.9),
            ("unsupervised-learning", 65, 0.6),
            ("experiment-tracking", 60, 0.5),
            ("responsible-ai", 55, 0.4),
            ("git", 60, 0.4),
        ],
    },
    {
        "id": "genai-product-engineer",
        "title": "Generative AI Product Engineer",
        "description": (
            "Ships user-facing generative AI features quickly, focusing on "
            "prompting, retrieval, agents and product-grade reliability."
        ),
        "aliases": [
            "generative ai product engineer",
            "ai product engineer",
            "llm application developer",
            "ai full stack",
        ],
        "skills": [
            ("python", 80, 0.95),
            ("git", 65, 0.5),
            ("apis", 80, 0.95),
            ("llm", 85, 1.0),
            ("prompt-engineering", 85, 1.0),
            ("embeddings", 75, 0.85),
            ("vector-databases", 70, 0.8),
            ("rag", 85, 1.0),
            ("ai-agents", 80, 0.95),
            ("llm-evaluation", 75, 0.85),
            ("responsible-ai", 60, 0.5),
            ("docker", 65, 0.7),
            ("cloud", 60, 0.65),
            ("system-design", 65, 0.7),
            ("testing", 60, 0.5),
            ("transformers", 55, 0.5),
            ("nlp", 55, 0.5),
        ],
    },
    {
        "id": "data-analyst",
        "title": "Data Analyst",
        "description": (
            "Answers business questions with SQL, spreadsheets, statistics and "
            "clear visual reporting."
        ),
        "aliases": ["data analyst", "business analyst", "analytics"],
        "skills": [
            ("sql", 85, 1.0),
            ("python", 65, 0.7),
            ("data-manipulation", 80, 0.95),
            ("data-visualization", 85, 1.0),
            ("statistics", 70, 0.85),
            ("ml-foundations", 45, 0.4),
            ("data-engineering", 50, 0.4),
            ("git", 45, 0.3),
        ],
    },
]

DEFAULT_ROLE_ID = "ai-engineer"
