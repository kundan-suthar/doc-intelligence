from langchain_aws import BedrockEmbeddings


embeddings = BedrockEmbeddings(
    model_id="amazon.titan-embed-text-v2:0",
    region_name="ap-south-1",
    model_kwargs={
        "dimensions": 1024,
        "normalize": True,
    },
)
