from agent import graph
from langchain_core.messages import HumanMessage

def run():
    print("🚀 Groq MCP Agent Ready\n")

    while True:
        user_input = input("You: ")

        if user_input.lower() == "exit":
            break

        result = graph.invoke({
            "messages": [HumanMessage(content=user_input)]
        })

        print("\nAI:", result["messages"][-1].content)
        print("-" * 50)

if __name__ == "__main__":
    run()