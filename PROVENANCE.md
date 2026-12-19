# Source and distribution status

This repository contains a standalone implementation, original tests, examples, setup instructions and an optional plain-text agent skill. No third-party source, SDK, model, certificate, build output or user configuration is vendored.

Runtime code uses the Python standard library and Windows system APIs. Python, Tk, Git and the optional host applications are supplied separately under their own terms. Building from source uses setuptools. The examples implement request formats using public interface conventions.

- [Windows data protection API](https://learn.microsoft.com/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
- [Git worktree layout](https://git-scm.com/docs/git-worktree)
- [OpenAI Responses](https://platform.openai.com/docs/api-reference/responses) and [Chat Completions](https://platform.openai.com/docs/api-reference/chat)
- [Gemini generateContent](https://ai.google.dev/api/generate-content)
- [DeepSeek Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/)

Private preview. No license is granted with this repository. Ownership review, license selection and any public distribution require a separate decision by the owner. Service and product names identify interoperability targets only.
