"""The assessment item bank.

Every item is tagged with a skill, a sub-topic and a difficulty (1 easy,
2 medium, 3 hard). The adaptive engine walks difficulty up and down based on
answers, and the per-topic tallies are what the adaptation loop uses to
localise a weakness (e.g. "gradient descent" inside "backpropagation").

Items are authored for this platform. When a skill has thin coverage and an
LLM key is configured, the assessment engine can generate extra items in the
same shape; those are stored with source="generated".
"""

from __future__ import annotations

# (skill_id, topic, difficulty, prompt, options, answer_index, explanation)
_Q = tuple[str, str, int, str, list[str], int, str]

QUESTIONS: list[_Q] = [
    # ------------------------------------------------------------- python
    (
        "python", "Syntax & data types", 1,
        "Which built-in type would you use to store unique, unordered values?",
        ["list", "set", "tuple", "dict"], 1,
        "A set stores unique elements without order. Lists and tuples allow duplicates.",
    ),
    (
        "python", "Functions & scope", 1,
        "What does this print?\n\ndef f(items=[]):\n    items.append(1)\n    return items\n\nprint(f(), f())",
        ["[1] [1]", "[1] [1, 1]", "[1, 1] [1, 1]", "TypeError"], 2,
        "Default arguments are evaluated once, so the same list is mutated and both calls show [1, 1].",
    ),
    (
        "python", "OOP", 2,
        "What is the main purpose of __init__ in a Python class?",
        [
            "It allocates memory for the object",
            "It initialises instance attributes after the object is created",
            "It is called when the object is garbage collected",
            "It defines class-level constants",
        ], 1,
        "__init__ initialises a newly created instance. __new__ handles allocation.",
    ),
    (
        "python", "Error handling", 2,
        "Which block runs whether or not an exception was raised?",
        ["except", "else", "finally", "raise"], 2,
        "finally always executes, which makes it the right place for cleanup.",
    ),
    (
        "python", "Modules", 3,
        "Why is a generator often preferred over returning a list for a large dataset?",
        [
            "Generators are always faster per element",
            "Generators produce items lazily, so memory stays constant",
            "Generators can be indexed like lists",
            "Generators automatically parallelise work",
        ], 1,
        "Generators yield one item at a time, keeping memory flat regardless of dataset size.",
    ),
    (
        "python", "OOP", 3,
        "What does a context manager (the `with` statement) guarantee?",
        [
            "The block runs in a separate thread",
            "__exit__ runs even if the block raises",
            "The object is deep-copied before use",
            "Exceptions inside the block are silently swallowed",
        ], 1,
        "__exit__ is always invoked, which is why `with` is the correct pattern for resources.",
    ),
    # ----------------------------------------------------------------- git
    (
        "git", "Commits & branches", 1,
        "Which command creates a new branch and switches to it?",
        ["git branch -d feature", "git checkout -b feature", "git merge feature", "git reset feature"], 1,
        "checkout -b (or `git switch -c`) creates and switches in one step.",
    ),
    (
        "git", "Merging & rebasing", 2,
        "What is the main difference between merge and rebase?",
        [
            "Merge deletes history; rebase preserves it",
            "Merge creates a commit joining two histories; rebase replays commits onto a new base",
            "They are identical apart from the command name",
            "Rebase can only be used on the main branch",
        ], 1,
        "Rebase rewrites commits onto a new base, producing linear history; merge records a join commit.",
    ),
    (
        "git", "Remotes", 3,
        "You pushed a commit containing a secret. What is the correct remediation?",
        [
            "Delete the file in a new commit",
            "Rotate the secret, then rewrite history to remove it",
            "Force push an empty branch",
            "Nothing - the file is gone once deleted",
        ], 1,
        "The secret is already exposed in history, so it must be rotated; rewriting history only limits further spread.",
    ),
    # ----------------------------------------------------------------- sql
    (
        "sql", "SELECT & filtering", 1,
        "Which clause filters rows before aggregation?",
        ["HAVING", "WHERE", "ORDER BY", "GROUP BY"], 1,
        "WHERE filters rows before grouping; HAVING filters groups afterwards.",
    ),
    (
        "sql", "Joins", 2,
        "A LEFT JOIN returns:",
        [
            "Only rows matching in both tables",
            "All rows from the left table, with NULLs where no match exists",
            "All rows from both tables",
            "Only rows unique to the left table",
        ], 1,
        "LEFT JOIN keeps every left row and fills unmatched right columns with NULL.",
    ),
    (
        "sql", "Window functions", 3,
        "Which is the correct way to rank rows within each group?",
        [
            "RANK() OVER (PARTITION BY dept ORDER BY salary DESC)",
            "RANK(dept) GROUP BY salary",
            "SELECT RANK(salary) FROM employees GROUP BY dept",
            "ORDER BY RANK(dept, salary)",
        ], 0,
        "PARTITION BY defines the window; ORDER BY defines ranking inside it.",
    ),
    # ---------------------------------------------------------- statistics
    (
        "statistics", "Descriptive statistics", 1,
        "Which measure of central tendency is most robust to outliers?",
        ["Mean", "Median", "Sum", "Standard deviation"], 1,
        "The median depends on rank, not magnitude, so extreme values barely move it.",
    ),
    (
        "statistics", "Probability distributions", 1,
        "In a normal distribution, roughly what fraction of values lie within one standard deviation of the mean?",
        ["50%", "68%", "95%", "99.7%"], 1,
        "The 68-95-99.7 rule: about 68% within 1 SD, 95% within 2, 99.7% within 3.",
    ),
    (
        "statistics", "Hypothesis testing", 2,
        "A p-value of 0.03 means:",
        [
            "There is a 3% chance the null hypothesis is true",
            "If the null hypothesis were true, data this extreme would occur 3% of the time",
            "The effect size is 3%",
            "The result is 97% likely to replicate",
        ], 1,
        "A p-value is the probability of the observed data (or more extreme) under the null, not the probability of the null.",
    ),
    (
        "statistics", "Sampling & bias", 2,
        "Your training data was collected only from users who completed signup. This is an example of:",
        ["Measurement error", "Selection bias", "Simpson's paradox", "Heteroscedasticity"], 1,
        "Conditioning on completion excludes a systematically different population - classic selection bias.",
    ),
    (
        "statistics", "Bayes rule", 3,
        "A test is 99% accurate for a disease affecting 1 in 10,000 people. A random person tests positive. Roughly what is the chance they have it?",
        ["99%", "About 1%", "About 50%", "Less than 0.01%"], 1,
        "With a very low base rate, false positives dominate: roughly 1% of positives are true positives.",
    ),
    (
        "statistics", "Hypothesis testing", 3,
        "You run 20 independent A/B tests at alpha = 0.05 with no true effects. How many false positives do you expect?",
        ["0", "About 1", "About 5", "About 10"], 1,
        "Each test has a 5% false-positive rate, so 20 x 0.05 = 1 expected false positive - the multiple comparisons problem.",
    ),
    # ------------------------------------------------------- linear algebra
    (
        "linear-algebra", "Vectors & matrices", 1,
        "If A is 3x4 and B is 4x2, what is the shape of A @ B?",
        ["3x2", "4x4", "2x3", "Undefined"], 0,
        "Inner dimensions must match (4 = 4); the result takes the outer dimensions 3x2.",
    ),
    (
        "linear-algebra", "Norms & distance", 1,
        "The dot product of two orthogonal vectors is:",
        ["1", "0", "Their magnitude product", "Undefined"], 1,
        "Orthogonal vectors have a zero dot product - the basis of cosine similarity being 0 at 90 degrees.",
    ),
    (
        "linear-algebra", "Matrix multiplication", 2,
        "Why is matrix multiplication not commutative?",
        [
            "Because floating point rounding differs",
            "Because AB and BA apply transformations in different orders and may not even have valid shapes",
            "It actually is commutative for square matrices",
            "Because determinants differ",
        ], 1,
        "Matrix products compose linear transformations; order changes the composition.",
    ),
    (
        "linear-algebra", "Eigenvalues", 3,
        "An eigenvector of a matrix A satisfies:",
        ["Av = 0", "Av = lambda*v for a scalar lambda", "A + v = lambda", "A^T v = v"], 1,
        "Eigenvectors keep their direction under A, scaled by the eigenvalue lambda.",
    ),
    # ---------------------------------------------------------- calculus
    (
        "calculus", "Derivatives", 1,
        "The derivative of a function at a point gives:",
        ["The area under the curve", "The instantaneous rate of change", "The average value", "The maximum value"], 1,
        "A derivative is the slope of the tangent - the instantaneous rate of change.",
    ),
    (
        "calculus", "Chain rule", 2,
        "For y = f(g(x)), the chain rule gives dy/dx =",
        ["f'(x) * g'(x)", "f'(g(x)) * g'(x)", "f(g'(x))", "f'(g'(x))"], 1,
        "Differentiate the outer function at the inner value, then multiply by the inner derivative.",
    ),
    (
        "calculus", "Gradients", 3,
        "The gradient of a scalar function points in the direction of:",
        ["Steepest descent", "Steepest ascent", "Zero curvature", "The nearest minimum"], 1,
        "The gradient points uphill, which is why gradient descent moves in the negative gradient direction.",
    ),
    # ------------------------------------------------------ data manipulation
    (
        "data-manipulation", "DataFrame indexing", 1,
        "In pandas, which selects rows by label?",
        ["df.iloc[]", "df.loc[]", "df.at_index()", "df.select()"], 1,
        ".loc is label-based, .iloc is integer-position based.",
    ),
    (
        "data-manipulation", "NumPy arrays", 1,
        "What does NumPy broadcasting do?",
        [
            "Sends arrays across processes",
            "Automatically expands compatible shapes so element-wise operations work",
            "Converts arrays to lists",
            "Shuffles array contents",
        ], 1,
        "Broadcasting stretches dimensions of size 1 so shapes align without copying data.",
    ),
    (
        "data-manipulation", "GroupBy & aggregation", 2,
        "df.groupby('city')['sales'].transform('mean') returns:",
        [
            "One row per city",
            "A Series aligned to the original index, with the group mean repeated",
            "A scalar",
            "The mean of all sales",
        ], 1,
        "transform preserves the original shape, which is what makes it useful for feature engineering.",
    ),
    (
        "data-manipulation", "Missing data", 2,
        "You fill missing values with the column mean computed over the whole dataset before splitting. What is wrong?",
        [
            "Nothing, this is standard",
            "Test-set information leaks into training",
            "The mean is undefined with NaNs",
            "It makes the model underfit",
        ], 1,
        "Statistics must be computed on the training split only, then applied to test data.",
    ),
    (
        "data-manipulation", "Joins & reshaping", 3,
        "A merge on a non-unique key in both frames produces:",
        ["An error", "The Cartesian product of matching rows", "Only the first match", "A NULL-filled result"], 1,
        "Many-to-many merges expand rows combinatorially - a common source of silent row explosions.",
    ),
    # ---------------------------------------------------------- ml foundations
    (
        "ml-foundations", "Supervised vs unsupervised", 1,
        "Which task is unsupervised?",
        ["Spam classification", "House price prediction", "Customer segmentation", "Sentiment analysis"], 2,
        "Segmentation finds structure without labels; the others require labelled targets.",
    ),
    (
        "ml-foundations", "Train/test split", 1,
        "Why hold out a test set?",
        [
            "To speed up training",
            "To estimate performance on data the model has never seen",
            "To increase model capacity",
            "To balance classes",
        ], 1,
        "A held-out set is the only honest estimate of generalisation.",
    ),
    (
        "ml-foundations", "Overfitting & regularisation", 2,
        "Training accuracy is 99% and validation accuracy is 61%. This indicates:",
        ["Underfitting", "Overfitting", "Data leakage", "Class imbalance"], 1,
        "A large train/validation gap is the signature of overfitting.",
    ),
    (
        "ml-foundations", "Bias-variance tradeoff", 2,
        "Increasing model complexity typically:",
        [
            "Reduces bias and increases variance",
            "Reduces both bias and variance",
            "Increases bias and reduces variance",
            "Has no effect on either",
        ], 0,
        "More flexible models fit the training data closer (lower bias) but vary more across samples.",
    ),
    (
        "ml-foundations", "Overfitting & regularisation", 3,
        "L1 regularisation differs from L2 mainly because it:",
        [
            "Trains faster",
            "Drives some coefficients exactly to zero, performing feature selection",
            "Only works on linear models",
            "Prevents all overfitting",
        ], 1,
        "The L1 penalty has a constant gradient toward zero, producing genuinely sparse solutions.",
    ),
    (
        "ml-foundations", "scikit-learn workflow", 3,
        "Why fit a scaler inside a Pipeline rather than before cross-validation?",
        [
            "It is faster",
            "So the scaler is refit on each training fold, preventing leakage",
            "Pipelines are required by scikit-learn",
            "To reduce memory usage",
        ], 1,
        "Scaling on the full dataset leaks validation-fold statistics into training.",
    ),
    # -------------------------------------------------------- classification
    (
        "classification", "Logistic regression", 1,
        "Logistic regression outputs:",
        ["An unbounded real number", "A probability between 0 and 1", "A class index only", "A distance"], 1,
        "The sigmoid squashes the linear score into (0, 1), interpretable as a probability.",
    ),
    (
        "classification", "Decision trees", 2,
        "What most directly controls overfitting in a decision tree?",
        ["Learning rate", "Maximum depth", "Batch size", "Number of features in the dataset"], 1,
        "Depth (plus min samples per leaf) limits how finely the tree can carve the training data.",
    ),
    (
        "classification", "Class imbalance", 2,
        "With 99% negatives, a model predicting 'negative' always gets 99% accuracy. The right response is:",
        [
            "Ship it, accuracy is high",
            "Use precision, recall or AUC and consider resampling or class weights",
            "Collect fewer negatives",
            "Switch to regression",
        ], 1,
        "Accuracy is meaningless under heavy imbalance; use metrics sensitive to the minority class.",
    ),
    (
        "classification", "Gradient boosting", 3,
        "Gradient boosting builds trees:",
        [
            "In parallel on bootstrap samples",
            "Sequentially, each fitting the residual errors of the ensemble so far",
            "By averaging random subspaces",
            "Using a single deep tree",
        ], 1,
        "Boosting is additive and sequential; bagging (random forests) is parallel and independent.",
    ),
    # ------------------------------------------------------- model evaluation
    (
        "model-evaluation", "Precision/recall/F1", 1,
        "Recall answers which question?",
        [
            "Of the items predicted positive, how many were correct?",
            "Of the actual positives, how many did we find?",
            "How accurate is the model overall?",
            "How fast does the model run?",
        ], 1,
        "Recall = TP / (TP + FN): coverage of the true positives.",
    ),
    (
        "model-evaluation", "Cross-validation", 2,
        "k-fold cross-validation is preferred over a single split when:",
        [
            "The dataset is very large",
            "The dataset is small and a single split gives a noisy estimate",
            "You need faster training",
            "The target is continuous",
        ], 1,
        "Averaging over folds reduces the variance of the performance estimate.",
    ),
    (
        "model-evaluation", "Data leakage", 2,
        "Which is a clear sign of data leakage?",
        [
            "Validation accuracy slightly below training",
            "Near-perfect validation performance that collapses in production",
            "Training loss decreasing smoothly",
            "A slow first epoch",
        ], 1,
        "Leakage produces implausibly good offline numbers that do not survive real data.",
    ),
    (
        "model-evaluation", "ROC & AUC", 3,
        "An AUC of 0.5 means:",
        [
            "The model is perfect",
            "The model ranks positives no better than random",
            "Half the predictions are correct",
            "The threshold is set at 0.5",
        ], 1,
        "AUC is the probability a random positive is ranked above a random negative; 0.5 is chance.",
    ),
    (
        "model-evaluation", "Error analysis", 3,
        "For a medical screening test, which error should usually be minimised first?",
        ["False positives", "False negatives", "Both equally", "Neither, optimise accuracy"], 1,
        "Missing a real case (false negative) is typically far costlier than a follow-up test.",
    ),
    # -------------------------------------------------------- neural networks
    (
        "neural-networks", "Activation functions", 1,
        "Why do neural networks need non-linear activation functions?",
        [
            "To speed up training",
            "Without them, stacked layers collapse into a single linear transformation",
            "To normalise the inputs",
            "To reduce the number of parameters",
        ], 1,
        "Composition of linear maps is linear; non-linearity is what gives depth its power.",
    ),
    (
        "neural-networks", "Loss functions", 1,
        "Which loss is standard for multi-class classification?",
        ["Mean squared error", "Cross-entropy", "Hinge distance", "Cosine similarity"], 1,
        "Cross-entropy matches the softmax output and penalises confident wrong predictions sharply.",
    ),
    (
        "neural-networks", "Perceptron & layers", 2,
        "A fully connected layer with 100 inputs and 50 outputs has how many weight parameters (excluding bias)?",
        ["150", "5000", "2500", "50"], 1,
        "100 x 50 = 5000 weights, plus 50 bias terms.",
    ),
    (
        "neural-networks", "Initialisation", 2,
        "What happens if all weights are initialised to zero?",
        [
            "Training is faster",
            "All neurons in a layer compute identical gradients and never differentiate",
            "The model overfits immediately",
            "Nothing - it is the recommended default",
        ], 1,
        "Symmetric initialisation means every unit stays identical; random init breaks the symmetry.",
    ),
    (
        "neural-networks", "Activation functions", 3,
        "ReLU is usually preferred over sigmoid in hidden layers because:",
        [
            "It is bounded",
            "It avoids gradient saturation for positive inputs and is cheap to compute",
            "It outputs probabilities",
            "It guarantees convergence",
        ], 1,
        "Sigmoid saturates at both ends, killing gradients; ReLU keeps a constant gradient for x > 0.",
    ),
    (
        "neural-networks", "Forward pass", 3,
        "Batch normalisation primarily helps by:",
        [
            "Reducing the number of parameters",
            "Stabilising layer input distributions, allowing higher learning rates",
            "Replacing the activation function",
            "Removing the need for a loss function",
        ], 1,
        "Normalising activations reduces internal covariate shift and smooths optimisation.",
    ),
    # ------------------------------------------------------- backpropagation
    (
        "backpropagation", "Gradient descent variants", 1,
        "What does the learning rate control?",
        [
            "How many layers the network has",
            "The size of each parameter update step",
            "The batch size",
            "The number of epochs",
        ], 1,
        "The learning rate scales the gradient step; too high diverges, too low crawls.",
    ),
    (
        "backpropagation", "Chain rule through layers", 1,
        "Backpropagation computes gradients by:",
        [
            "Randomly perturbing weights",
            "Applying the chain rule backwards from the loss through each layer",
            "Solving a linear system",
            "Taking finite differences for every weight",
        ], 1,
        "Backprop is reverse-mode automatic differentiation: one backward pass gives every gradient.",
    ),
    (
        "backpropagation", "Learning rate", 2,
        "Training loss oscillates wildly and sometimes increases. The most likely cause is:",
        ["Learning rate too high", "Learning rate too low", "Too much dropout", "Batch size too large"], 0,
        "Overshooting the minimum produces oscillation; lower the learning rate or add warmup.",
    ),
    (
        "backpropagation", "Vanishing/exploding gradients", 2,
        "Vanishing gradients in a deep network cause:",
        [
            "The last layers to stop learning",
            "The early layers to receive almost no gradient signal and stop learning",
            "The loss to become negative",
            "Immediate overfitting",
        ], 1,
        "Repeated multiplication by small derivatives shrinks the signal before it reaches early layers.",
    ),
    (
        "backpropagation", "Optimisers (SGD, Adam)", 3,
        "What does Adam add over plain SGD?",
        [
            "Automatic architecture search",
            "Per-parameter adaptive step sizes using running estimates of gradient mean and variance",
            "Guaranteed global optimum",
            "Elimination of the learning rate",
        ], 1,
        "Adam maintains first and second moment estimates, giving each parameter its own effective step size.",
    ),
    (
        "backpropagation", "Chain rule through layers", 3,
        "For loss L, layer output z = Wx + b, and activation a = f(z), dL/dW equals:",
        [
            "dL/da * x",
            "dL/da * f'(z) * x^T",
            "f'(z) * W",
            "dL/dz * W^T",
        ], 1,
        "Chain the loss gradient through the activation derivative, then multiply by the layer input.",
    ),
    # ------------------------------------------------------------- pytorch
    (
        "pytorch", "Tensors & autograd", 1,
        "What does requires_grad=True do on a tensor?",
        [
            "Moves it to the GPU",
            "Tells autograd to track operations so gradients can be computed",
            "Makes it read-only",
            "Converts it to float64",
        ], 1,
        "Autograd builds a graph only for tensors that require gradients.",
    ),
    (
        "pytorch", "Training loop", 1,
        "Why call optimizer.zero_grad() each iteration?",
        [
            "To reset the model weights",
            "Because PyTorch accumulates gradients by default",
            "To free GPU memory",
            "To shuffle the data",
        ], 1,
        "Gradients accumulate across backward calls, so they must be cleared between steps.",
    ),
    (
        "pytorch", "nn.Module", 2,
        "What is the correct order in a standard training step?",
        [
            "backward, zero_grad, forward, step",
            "zero_grad, forward, loss, backward, step",
            "forward, step, backward, zero_grad",
            "step, forward, backward, zero_grad",
        ], 1,
        "Clear gradients, run the forward pass, compute loss, backpropagate, then update.",
    ),
    (
        "pytorch", "GPU usage", 2,
        "model.eval() primarily:",
        [
            "Freezes all parameters",
            "Switches dropout and batch norm to inference behaviour",
            "Disables gradient computation",
            "Loads the best checkpoint",
        ], 1,
        "eval() changes layer behaviour; use torch.no_grad() separately to skip gradient tracking.",
    ),
    (
        "pytorch", "DataLoader", 3,
        "You see 'CUDA out of memory' during training. Which change is least likely to help?",
        [
            "Reducing batch size",
            "Using gradient accumulation",
            "Increasing the learning rate",
            "Using mixed precision",
        ], 2,
        "The learning rate does not affect memory footprint at all.",
    ),
    # ----------------------------------------------------------------- cnn
    (
        "cnn", "Convolution & filters", 1,
        "The main advantage of convolution over a fully connected layer for images is:",
        [
            "It uses more parameters",
            "Weight sharing and locality drastically reduce parameters while preserving spatial structure",
            "It removes the need for activations",
            "It works only on grayscale images",
        ], 1,
        "A shared kernel slides over the image, detecting the same feature anywhere with few parameters.",
    ),
    (
        "cnn", "Pooling", 2,
        "Max pooling provides:",
        [
            "More parameters",
            "Spatial downsampling and small translation invariance",
            "Higher resolution features",
            "Gradient clipping",
        ], 1,
        "Pooling shrinks feature maps and makes the representation less sensitive to small shifts.",
    ),
    (
        "cnn", "Transfer learning", 3,
        "When fine-tuning a pretrained CNN on a small dataset, a common first step is:",
        [
            "Train all layers from scratch at a high learning rate",
            "Freeze early layers and train only the head, then unfreeze gradually with a low learning rate",
            "Remove all convolution layers",
            "Increase the batch size to the dataset size",
        ], 1,
        "Early layers hold general features; training only the head first avoids destroying them.",
    ),
    # ----------------------------------------------------- sequence models
    (
        "sequence-models", "RNN & LSTM", 1,
        "RNNs process sequences by:",
        [
            "Looking at all tokens simultaneously",
            "Maintaining a hidden state passed from step to step",
            "Sorting the sequence first",
            "Converting text to images",
        ], 1,
        "The recurrent hidden state is the memory carried along the sequence.",
    ),
    (
        "sequence-models", "Attention mechanism", 2,
        "Attention lets a model:",
        [
            "Compress the sequence to one vector",
            "Weight all positions directly when producing each output, regardless of distance",
            "Skip training",
            "Process only the last token",
        ], 1,
        "Attention removes the fixed-length bottleneck by letting each output look at every input position.",
    ),
    (
        "sequence-models", "Sequence-to-sequence", 3,
        "LSTMs improve on vanilla RNNs mainly by:",
        [
            "Being smaller",
            "Using gates to control information flow, mitigating vanishing gradients over long sequences",
            "Removing the hidden state",
            "Using convolutions",
        ], 1,
        "The cell state plus input/forget/output gates preserve gradient signal across many steps.",
    ),
    # ----------------------------------------------------------------- nlp
    (
        "nlp", "Tokenisation", 1,
        "Subword tokenisation (like BPE) exists mainly to:",
        [
            "Make text shorter than characters",
            "Handle rare and unseen words without an unbounded vocabulary",
            "Remove punctuation",
            "Translate between languages",
        ], 1,
        "Subwords give full coverage of unseen words with a fixed, manageable vocabulary.",
    ),
    (
        "nlp", "TF-IDF", 2,
        "TF-IDF down-weights a term that:",
        [
            "Appears rarely in the corpus",
            "Appears in almost every document",
            "Is long",
            "Appears at the start of a document",
        ], 1,
        "The inverse document frequency term shrinks the weight of ubiquitous words.",
    ),
    (
        "nlp", "Named entity recognition", 3,
        "Why is accuracy a poor metric for named entity recognition?",
        [
            "Entities are rare, so predicting 'no entity' everywhere scores well",
            "Accuracy cannot be computed for text",
            "NER has no ground truth",
            "Accuracy requires probabilities",
        ], 0,
        "Token-level class imbalance makes accuracy misleading; use entity-level precision/recall/F1.",
    ),
    # ---------------------------------------------------------- embeddings
    (
        "embeddings", "Cosine similarity", 1,
        "Cosine similarity between two embeddings measures:",
        [
            "Their magnitude difference",
            "The angle between them, ignoring magnitude",
            "Their element-wise sum",
            "Their token overlap",
        ], 1,
        "Cosine similarity normalises by length, comparing direction only.",
    ),
    (
        "embeddings", "Word & sentence embeddings", 1,
        "Two sentences with no shared words can still have high embedding similarity because:",
        [
            "Embeddings hash the text",
            "Embeddings capture meaning, not surface tokens",
            "Cosine similarity ignores content",
            "The model memorised them",
        ], 1,
        "Dense semantic representations place paraphrases close together regardless of vocabulary.",
    ),
    (
        "embeddings", "Chunking strategies", 2,
        "Chunks that are too large in a retrieval system typically cause:",
        [
            "Missing results entirely",
            "Diluted embeddings and irrelevant context in the prompt",
            "Faster retrieval",
            "Lower storage cost",
        ], 1,
        "A large chunk mixes several topics, so its single vector represents none of them precisely.",
    ),
    (
        "embeddings", "Semantic search", 2,
        "Why do production retrieval systems often combine keyword and vector search?",
        [
            "Keyword search is always better",
            "Hybrid search catches exact identifiers that embeddings miss, plus semantic matches keywords miss",
            "To reduce index size",
            "Because vector search cannot be filtered",
        ], 1,
        "Exact tokens (error codes, product names) are keyword strengths; paraphrase is a vector strength.",
    ),
    (
        "embeddings", "Embedding models", 3,
        "You switch to a new embedding model in a live RAG system. What must you do?",
        [
            "Nothing, embeddings are interchangeable",
            "Re-embed the entire corpus, since vectors from different models are not comparable",
            "Only re-embed new documents",
            "Increase the chunk size",
        ], 1,
        "Different models produce different vector spaces; mixing them makes similarity meaningless.",
    ),
    # ----------------------------------------------------------- transformers
    (
        "transformers", "Self-attention", 1,
        "In self-attention, each token attends to:",
        ["Only the previous token", "Every token in the sequence (subject to masking)", "Only itself", "Random tokens"], 1,
        "Self-attention compares each token against all others, which is why context is global.",
    ),
    (
        "transformers", "Positional encoding", 1,
        "Why do transformers need positional encoding?",
        [
            "To reduce parameters",
            "Because attention is permutation-invariant and would otherwise ignore word order",
            "To normalise the input",
            "To speed up training",
        ], 1,
        "Without positional information, 'dog bites man' and 'man bites dog' are identical to attention.",
    ),
    (
        "transformers", "Multi-head attention", 2,
        "Multiple attention heads allow the model to:",
        [
            "Train faster on one GPU",
            "Attend to different relationship types in different representation subspaces simultaneously",
            "Reduce the vocabulary",
            "Skip the feed-forward layer",
        ], 1,
        "Each head learns a different pattern - syntax, coreference, position - then results are concatenated.",
    ),
    (
        "transformers", "Encoder vs decoder", 2,
        "A decoder-only model uses causal masking so that:",
        [
            "Padding is ignored",
            "A position cannot attend to future tokens, making next-token prediction valid",
            "Attention is faster",
            "The vocabulary stays small",
        ], 1,
        "Causal masking prevents the model from seeing the answer it is being asked to predict.",
    ),
    (
        "transformers", "Self-attention", 3,
        "Self-attention cost grows with sequence length n as:",
        ["O(n)", "O(n log n)", "O(n^2)", "O(1)"], 2,
        "Every token attends to every other token, giving a quadratic attention matrix.",
    ),
    (
        "transformers", "Pretraining objectives", 3,
        "BERT is pretrained with masked language modelling, GPT with next-token prediction. The practical consequence is:",
        [
            "BERT is better at generation",
            "BERT sees bidirectional context and suits understanding tasks; GPT suits generation",
            "They are interchangeable",
            "GPT cannot be fine-tuned",
        ], 1,
        "The pretraining objective determines whether a model sees future context, and therefore what it is good at.",
    ),
    # ----------------------------------------------------------------- llm
    (
        "llm", "Tokens & context windows", 1,
        "A context window limits:",
        [
            "How fast the model responds",
            "The total tokens of input plus output the model can consider at once",
            "The number of requests per minute",
            "The vocabulary size",
        ], 1,
        "Everything - system prompt, history, retrieved context, output - shares the same budget.",
    ),
    (
        "llm", "Sampling & temperature", 1,
        "Lowering the temperature makes output:",
        ["More random", "More deterministic and focused", "Longer", "Shorter"], 1,
        "Temperature flattens or sharpens the token distribution; low temperature favours the top tokens.",
    ),
    (
        "llm", "Hallucination & limits", 2,
        "The most reliable way to reduce factual hallucination about your own data is:",
        [
            "Raising the temperature",
            "Providing the relevant source text in the prompt and asking for grounded answers",
            "Asking the model to be confident",
            "Using a longer system prompt",
        ], 1,
        "Grounding in retrieved source text replaces recall with reading.",
    ),
    (
        "llm", "Instruction tuning & RLHF", 2,
        "Instruction tuning primarily changes:",
        [
            "The model's factual knowledge",
            "How well the model follows instructions and formats responses",
            "The tokenizer",
            "The context window size",
        ], 1,
        "Instruction tuning aligns behaviour with requests; it does not add substantial new knowledge.",
    ),
    (
        "llm", "Model selection", 3,
        "Your extraction endpoint needs low latency and strict JSON. The best design is:",
        [
            "Highest-capability model, free-form output, parse with regex",
            "Appropriately sized model with a constrained JSON schema and a deterministic fallback",
            "Ask the model to try again until valid",
            "Increase max_tokens and temperature",
        ], 1,
        "Constrained output plus a fallback path is both faster and more reliable than retry loops.",
    ),
    (
        "llm", "Tokens & context windows", 3,
        "Prompt caching reduces cost mainly when:",
        [
            "The prompt changes completely each request",
            "A long, stable prefix is reused across many requests",
            "Output is very long",
            "Temperature is zero",
        ], 1,
        "Caching is a prefix match - stability at the front of the prompt is what produces hits.",
    ),
    # --------------------------------------------------- prompt engineering
    (
        "prompt-engineering", "Instruction design", 1,
        "Which prompt is most likely to produce consistent output?",
        [
            "'Tell me about this data'",
            "'Return JSON with keys name, role and years_experience. Use null when unknown.'",
            "'Analyse thoroughly'",
            "'Be smart about this'",
        ], 1,
        "Explicit schema and null-handling rules remove ambiguity about the expected shape.",
    ),
    (
        "prompt-engineering", "Few-shot prompting", 2,
        "Few-shot examples help most when:",
        [
            "The task is trivial",
            "The output format or edge-case handling is hard to describe in words",
            "You want shorter prompts",
            "The model has no system prompt",
        ], 1,
        "Examples communicate format and edge cases faster than prose specifications.",
    ),
    (
        "prompt-engineering", "Prompt evaluation", 3,
        "You changed a prompt and it looks better on three examples. What should you do before shipping?",
        [
            "Ship it, three examples is enough",
            "Run it against a held-out eval set and compare pass rates to the previous version",
            "Increase the temperature",
            "Add more instructions",
        ], 1,
        "Prompt changes regress silently; only a fixed eval set catches it.",
    ),
    # ------------------------------------------------------ vector databases
    (
        "vector-databases", "ANN indexes", 1,
        "Approximate nearest neighbour search trades:",
        ["Memory for speed only", "A small amount of recall for a large speed gain", "Accuracy for storage", "Nothing"], 1,
        "ANN indexes accept slightly imperfect recall in exchange for sub-linear query time.",
    ),
    (
        "vector-databases", "Metadata filtering", 2,
        "Why does metadata filtering matter in a production vector store?",
        [
            "It reduces embedding dimensions",
            "It restricts results by tenant, date or permission before or during similarity search",
            "It replaces the need for embeddings",
            "It speeds up embedding generation",
        ], 1,
        "Filtering is how multi-tenancy and access control are enforced on retrieval.",
    ),
    (
        "vector-databases", "Index tuning", 3,
        "Increasing HNSW's efSearch parameter typically:",
        [
            "Lowers recall and latency",
            "Raises recall and latency",
            "Has no effect on recall",
            "Reduces index build time",
        ], 1,
        "A wider search frontier finds more true neighbours at the cost of more work per query.",
    ),
    # ----------------------------------------------------------------- rag
    (
        "rag", "Chunking strategies", 1,
        "In a RAG pipeline, the retrieval step happens:",
        [
            "After the model generates its answer",
            "Before generation, to supply relevant context in the prompt",
            "During model training",
            "Only when the model asks",
        ], 1,
        "Retrieve first, then generate conditioned on what was retrieved.",
    ),
    (
        "rag", "Retrieval & reranking", 2,
        "A reranker improves RAG quality by:",
        [
            "Generating more text",
            "Re-scoring the top-k candidates with a more accurate model to reorder them",
            "Reducing the number of documents indexed",
            "Compressing embeddings",
        ], 1,
        "Cheap retrieval casts a wide net; an expensive cross-encoder then picks the genuinely relevant ones.",
    ),
    (
        "rag", "RAG evaluation", 2,
        "Your RAG system gives fluent but wrong answers. Where do you look first?",
        [
            "The generation temperature",
            "Retrieval quality - whether the right chunks are being returned at all",
            "The system prompt length",
            "The output token limit",
        ], 1,
        "Generation cannot be grounded in context that was never retrieved; measure retrieval recall first.",
    ),
    (
        "rag", "Grounding & citations", 3,
        "Which technique most directly reduces unsupported claims in RAG output?",
        [
            "Raising temperature",
            "Requiring the model to cite the retrieved chunk supporting each claim, and rejecting uncited claims",
            "Using a larger context window",
            "Retrieving more chunks",
        ], 1,
        "Forcing attributable citations makes ungrounded statements detectable and blockable.",
    ),
    (
        "rag", "Context assembly", 3,
        "Retrieving 50 chunks instead of 5 often makes answers worse because:",
        [
            "Retrieval becomes slower",
            "Relevant context gets diluted among distractors the model must ignore",
            "Embeddings degrade",
            "The index grows",
        ], 1,
        "More context is not better context; precision at the top of the ranking matters more than volume.",
    ),
    # ------------------------------------------------------------ ai agents
    (
        "ai-agents", "Function/tool calling", 1,
        "In tool calling, who actually executes the tool?",
        [
            "The model, internally",
            "Your application, which then returns the result to the model",
            "The tokenizer",
            "The vector database",
        ], 1,
        "The model emits a structured request; your code runs it and feeds the result back.",
    ),
    (
        "ai-agents", "Agent loop design", 2,
        "When is a deterministic workflow preferable to an agent loop?",
        [
            "Always",
            "When the steps are known in advance and do not need model-driven branching",
            "When the task is open-ended",
            "When tools are involved",
        ], 1,
        "Agents pay latency and reliability costs; use them only when the path genuinely cannot be pre-specified.",
    ),
    (
        "ai-agents", "Failure handling", 2,
        "A tool returns an error mid-loop. The most robust handling is:",
        [
            "Crash the request",
            "Return the error to the model as a tool result so it can adapt or report failure",
            "Silently retry forever",
            "Return an empty result and continue",
        ], 1,
        "Surfacing errors as tool results keeps the model informed; silent empties cause confident wrong answers.",
    ),
    (
        "ai-agents", "Planning & decomposition", 3,
        "The most common cause of runaway cost in agent systems is:",
        [
            "Large system prompts",
            "Unbounded loops where the model keeps calling tools without a stopping condition or budget",
            "Using JSON output",
            "Caching",
        ], 1,
        "Every iteration resends growing history; without a step or token budget, cost compounds.",
    ),
    # ------------------------------------------------------ llm evaluation
    (
        "llm-evaluation", "Eval set design", 1,
        "A good LLM eval set should:",
        [
            "Contain only easy cases",
            "Be fixed, versioned and include known failure modes and edge cases",
            "Be regenerated every run",
            "Contain a single example",
        ], 1,
        "Comparability across versions requires a stable, versioned set that includes hard cases.",
    ),
    (
        "llm-evaluation", "LLM-as-judge", 2,
        "A known weakness of LLM-as-judge is:",
        [
            "It cannot score text",
            "Bias toward longer or more confident-sounding answers",
            "It is always slower than humans",
            "It requires fine-tuning",
        ], 1,
        "Judges reward verbosity and confidence; calibrate against human labels and use explicit rubrics.",
    ),
    (
        "llm-evaluation", "Guardrails", 3,
        "Which is the strongest guardrail against an LLM returning malformed data to downstream code?",
        [
            "Asking nicely in the prompt",
            "Validating against a schema and failing over to a deterministic path on validation error",
            "Logging the output",
            "Raising max_tokens",
        ], 1,
        "Validation plus an explicit fallback is the only guarantee; prompts are best-effort.",
    ),
    # ------------------------------------------------------------ fine-tuning
    (
        "fine-tuning", "Fine-tune vs prompt", 1,
        "You should usually try which first?",
        ["Fine-tuning", "Prompting and retrieval", "Pretraining from scratch", "Quantisation"], 1,
        "Prompting and RAG are far cheaper and faster to iterate; fine-tune only when they plateau.",
    ),
    (
        "fine-tuning", "LoRA & QLoRA", 2,
        "LoRA reduces fine-tuning cost by:",
        [
            "Training only small low-rank adapter matrices while freezing base weights",
            "Reducing the dataset size",
            "Removing layers from the model",
            "Skipping backpropagation",
        ], 0,
        "Only the injected low-rank matrices receive gradients, cutting memory and storage dramatically.",
    ),
    (
        "fine-tuning", "Dataset construction", 3,
        "Fine-tuning is the right tool primarily when you need:",
        [
            "New factual knowledge injected into the model",
            "Consistent behaviour, format or style that prompting cannot reliably produce",
            "A larger context window",
            "Lower inference latency only",
        ], 1,
        "Fine-tuning shapes behaviour; facts belong in retrieval, where they can be updated.",
    ),
    # ---------------------------------------------------------- responsible ai
    (
        "responsible-ai", "Bias & fairness", 1,
        "A model trained on historical hiring data may:",
        [
            "Be automatically fair",
            "Reproduce and amplify past discriminatory patterns",
            "Ignore protected attributes by default",
            "Require no evaluation",
        ], 1,
        "Models learn the patterns in their data, including the unfair ones.",
    ),
    (
        "responsible-ai", "Privacy", 2,
        "Removing names from a dataset guarantees anonymity:",
        [
            "Always",
            "No - combinations of remaining attributes can re-identify individuals",
            "Only for small datasets",
            "Only in the EU",
        ], 1,
        "Quasi-identifiers such as postcode, birth date and gender often re-identify people uniquely.",
    ),
    # ----------------------------------------------------------------- apis
    (
        "apis", "REST design", 1,
        "Which HTTP status indicates the client sent invalid data?",
        ["200", "400", "500", "301"], 1,
        "4xx indicates a client error; 400 is the generic invalid-request response.",
    ),
    (
        "apis", "Pydantic validation", 2,
        "In FastAPI, declaring a Pydantic model as the request body gives you:",
        [
            "Only documentation",
            "Automatic parsing, validation and a 422 response on invalid input",
            "Database persistence",
            "Authentication",
        ], 1,
        "FastAPI validates against the model and returns a structured error automatically.",
    ),
    (
        "apis", "Async endpoints", 2,
        "Calling a blocking, CPU-bound function directly inside an async def endpoint:",
        [
            "Is fine, FastAPI handles it",
            "Blocks the event loop and stalls other requests",
            "Automatically runs in a thread",
            "Raises an exception",
        ], 1,
        "Blocking work in the event loop starves every other coroutine; offload it to a thread or process.",
    ),
    (
        "apis", "Auth", 3,
        "Where should an API key for a third-party service live?",
        [
            "In the frontend bundle",
            "In a server-side environment variable, never sent to the client",
            "In the URL query string",
            "In a public config file",
        ], 1,
        "Any secret shipped to the browser is public; keep it server-side only.",
    ),
    # ---------------------------------------------------------------- docker
    (
        "docker", "Images & layers", 1,
        "A Docker image is:",
        [
            "A running process",
            "A read-only template used to create containers",
            "A virtual machine",
            "A network configuration",
        ], 1,
        "Images are immutable templates; containers are running instances of them.",
    ),
    (
        "docker", "Dockerfile", 2,
        "Why copy requirements.txt and install dependencies before copying application code?",
        [
            "It is required by Docker",
            "So the dependency layer stays cached when only application code changes",
            "To reduce image size",
            "To avoid permission errors",
        ], 1,
        "Layer caching keys on file content; putting stable steps first avoids reinstalling on every build.",
    ),
    (
        "docker", "Volumes & networking", 3,
        "Data written inside a container without a volume is:",
        [
            "Persisted to the host automatically",
            "Lost when the container is removed",
            "Shared with all containers",
            "Written to the image",
        ], 1,
        "The writable layer dies with the container; volumes provide persistence.",
    ),
    # ----------------------------------------------------------------- cloud
    (
        "cloud", "Secrets & config", 1,
        "Configuration that differs between environments should be supplied via:",
        ["Hardcoded constants", "Environment variables or a secrets manager", "Comments", "The image name"], 1,
        "Externalised config lets the same artifact run in dev, staging and production.",
    ),
    (
        "cloud", "Compute services", 2,
        "A serverless function is a poor fit when the workload:",
        [
            "Is short and bursty",
            "Needs a long-lived GPU and warm model weights",
            "Is event-driven",
            "Has unpredictable traffic",
        ], 1,
        "Cold starts and execution limits make serverless a bad host for large resident models.",
    ),
    (
        "cloud", "Monitoring", 3,
        "The most useful first metric for an LLM-backed endpoint is:",
        [
            "CPU utilisation",
            "p95 latency together with error and fallback rates",
            "Disk usage",
            "Number of deployments",
        ], 1,
        "Tail latency and how often you fall back tell you what users actually experience.",
    ),
    # ---------------------------------------------------------------- mlops
    (
        "mlops", "Monitoring & drift", 1,
        "Model drift means:",
        [
            "The model file is corrupted",
            "The relationship between inputs and target changes over time, degrading performance",
            "The server clock is wrong",
            "Training takes longer",
        ], 1,
        "The world moves; a model frozen at training time slowly stops matching it.",
    ),
    (
        "mlops", "Model serving", 2,
        "A model registry primarily provides:",
        [
            "Faster inference",
            "Versioning, lineage and stage promotion for trained models",
            "Data labelling",
            "Feature engineering",
        ], 1,
        "The registry answers 'which model is in production, trained on what, by whom'.",
    ),
    (
        "mlops", "CI/CD for ML", 3,
        "Beyond unit tests, an ML deployment pipeline should also gate on:",
        [
            "Code coverage only",
            "Model quality metrics on a held-out set, compared against the current production model",
            "Build time",
            "Docker image size",
        ], 1,
        "A green test suite says nothing about whether the new model is actually better.",
    ),
    # -------------------------------------------------------------- testing
    (
        "testing", "pytest basics", 1,
        "A good unit test is:",
        [
            "Dependent on network access",
            "Fast, isolated and deterministic",
            "Testing the whole system at once",
            "Written after deployment",
        ], 1,
        "Isolation and determinism are what make a failing test a useful signal.",
    ),
    (
        "testing", "Mocking", 2,
        "You mock an external API in tests primarily to:",
        [
            "Make tests slower",
            "Remove network flakiness and control the responses under test",
            "Test the third party",
            "Avoid writing assertions",
        ], 1,
        "Mocking isolates your logic from someone else's uptime.",
    ),
    # ------------------------------------------------------ feature engineering
    (
        "feature-engineering", "Encoding categoricals", 1,
        "One-hot encoding a categorical column with 10,000 unique values causes:",
        [
            "No problem at all",
            "A very high-dimensional sparse matrix; target or hash encoding is usually better",
            "Automatic dimensionality reduction",
            "Loss of the target variable",
        ], 1,
        "High-cardinality one-hot encoding explodes dimensionality; use alternatives.",
    ),
    (
        "feature-engineering", "Scaling", 2,
        "Which model is least sensitive to feature scaling?",
        ["k-nearest neighbours", "Gradient boosted trees", "SVM with RBF kernel", "Neural networks"], 1,
        "Tree splits depend on ordering, not distance, so monotonic rescaling changes nothing.",
    ),
    # ------------------------------------------------------------ regression
    (
        "regression", "Linear regression", 1,
        "Ordinary least squares minimises:",
        ["Absolute errors", "Squared errors", "Classification error", "Log loss"], 1,
        "OLS minimises the sum of squared residuals, which is why it is outlier-sensitive.",
    ),
    (
        "regression", "Multicollinearity", 3,
        "Highly correlated predictors mainly harm:",
        [
            "Predictive accuracy",
            "The stability and interpretability of individual coefficients",
            "Training speed",
            "The intercept only",
        ], 1,
        "Predictions can stay fine while coefficients swing wildly between samples.",
    ),
    # ------------------------------------------------- unsupervised learning
    (
        "unsupervised-learning", "k-means", 1,
        "k-means requires you to specify:",
        ["The labels", "The number of clusters k", "The learning rate", "A test set"], 1,
        "k is a hyperparameter, typically chosen with the elbow or silhouette method.",
    ),
    (
        "unsupervised-learning", "PCA", 2,
        "PCA finds directions that:",
        [
            "Best separate the labelled classes",
            "Maximise variance in the data",
            "Minimise the number of samples",
            "Maximise correlation with the target",
        ], 1,
        "PCA is unsupervised: it maximises retained variance without reference to labels.",
    ),
    # ---------------------------------------------------- data visualization
    (
        "data-visualization", "Chart selection", 1,
        "To show the distribution of a single continuous variable, use:",
        ["A pie chart", "A histogram", "A line chart of raw values", "A stacked bar"], 1,
        "Histograms (or box/violin plots) are built for distributions.",
    ),
    (
        "data-visualization", "Storytelling with data", 2,
        "Truncating a bar chart's y-axis at a non-zero value:",
        [
            "Is always fine",
            "Exaggerates differences and is usually misleading for bars",
            "Is required for large numbers",
            "Improves accessibility",
        ], 1,
        "Bar length encodes magnitude, so a truncated axis distorts the comparison.",
    ),
    # ------------------------------------------------------- data engineering
    (
        "data-engineering", "ETL vs ELT", 2,
        "ELT differs from ETL in that:",
        [
            "There is no transformation",
            "Raw data is loaded into the warehouse first and transformed there",
            "It cannot handle large data",
            "It requires no orchestration",
        ], 1,
        "ELT pushes transformation into the warehouse, keeping raw data available for reprocessing.",
    ),
    (
        "data-engineering", "Data quality", 3,
        "The most effective place to catch bad data is:",
        [
            "In the dashboard",
            "At ingestion, with schema and constraint checks that fail loudly",
            "During model training",
            "In production inference",
        ], 1,
        "Failing early keeps corrupted data from propagating through every downstream system.",
    ),
    # -------------------------------------------------------- system design
    (
        "system-design", "Latency & caching",  2,
        "Your AI endpoint has a p95 of 9 seconds. The best first move is:",
        [
            "Buy a bigger server",
            "Cache repeated computations and return a fast deterministic result while the slow path runs",
            "Remove validation",
            "Increase the timeout",
        ], 1,
        "Caching and graceful degradation address perceived latency without re-architecting.",
    ),
    (
        "system-design", "Fallback design", 3,
        "The point of a deterministic fallback behind an LLM feature is:",
        [
            "To save money only",
            "To keep the product usable when the model is slow, rate-limited or unavailable",
            "To replace testing",
            "To improve model quality",
        ], 1,
        "External dependencies fail; a fallback converts an outage into a degraded but working experience.",
    ),
    # --------------------------------------------------- experiment tracking
    (
        "experiment-tracking", "Reproducibility", 2,
        "To reproduce a training run six months later you minimally need:",
        [
            "The final metric",
            "Code version, data version, hyperparameters and environment",
            "The trained weights only",
            "A screenshot of the loss curve",
        ], 1,
        "Reproducibility requires every input to the run, not just its output.",
    ),
]
