# Reusable UI components

The files in src/components/ui/ were generated from the official shadcn/ui registry on 2026-10-11
using its CLI. They use Radix primitives and Tailwind. Delta's Button and Badge defaults and
theme tokens are adapted locally; project-sheet.tsx composes the shared Sheet for catalogue focus.
Forms, native selects, checkboxes, labels, cards, tables, alerts, badges and tabs are used throughout
the application. The generated components are reusable source code, not a remote runtime service.

Source: https://github.com/shadcn-ui/ui (MIT).

MIT License

Copyright (c) 2023 shadcn

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

All package versions are recorded in bun.lock. Package distributions retain their individual
licenses. No external scripts/fonts or Markdown images are loaded at runtime.
