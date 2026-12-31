# PDF Chat frontend

React, TypeScript and Vite. Needs Node 22 or newer.

```
npm install
npm run dev      # http://localhost:5173
npm test
npm run build    # type-checks, then writes dist/
```

The dev server forwards `/api/*` to the backend at `http://127.0.0.1:8000`. To use
another address, copy `.env.example` to `.env` and change `BACKEND_URL`.

The backend has no CORS setup, so in production serve `dist/` and the API from the
same origin, with a reverse proxy that maps `/api/` to the backend and does not
buffer responses (answers are streamed).

PDFs are drawn with `react-pdf` (PDF.js), which the build copies extra files for into
`dist/pdfjs/`. Serve `.mjs` files as JavaScript and `.wasm` files as `application/wasm`.

Documents and chats are stored by the backend. The browser keeps only the sign-in token.
