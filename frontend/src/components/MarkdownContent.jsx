import React, { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Check, Copy } from 'lucide-react'

function CodeBlock({ language, children }) {
  const [copied, setCopied] = useState(false)
  const codeText = String(children).replace(/\n$/, '')

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(codeText)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      // Clipboard may be unavailable in non-HTTPS contexts
    }
  }

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-slate-200 bg-slate-900 text-slate-100 shadow-sm">
      <div className="flex items-center justify-between border-b border-slate-800 bg-slate-950/60 px-3.5 py-1.5 text-[11px] font-mono text-slate-400">
        <span>{language || 'code'}</span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-slate-300 hover:bg-slate-800 hover:text-white transition-colors"
        >
          {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="overflow-x-auto p-3.5 text-[12.5px] leading-relaxed font-mono">
        <code>{codeText}</code>
      </pre>
    </div>
  )
}

export function MarkdownContent({ content }) {
  if (!content) return null

  return (
    <div className="min-w-0 text-[13.5px] sm:text-[14px] leading-relaxed text-text-heading break-words">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => (
            <h1 className="mt-4 mb-2 pb-1.5 border-b border-border-default text-lg font-bold tracking-tight text-text-heading first:mt-0">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="mt-4 mb-2 pb-1 border-b border-border-default/70 text-base font-semibold tracking-tight text-text-heading first:mt-0">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="mt-3.5 mb-1.5 text-[15px] font-semibold text-text-heading first:mt-0">
              {children}
            </h3>
          ),
          h4: ({ children }) => (
            <h4 className="mt-3 mb-1 text-sm font-semibold text-text-heading first:mt-0">
              {children}
            </h4>
          ),
          p: ({ children }) => <p className="my-2 first:mt-0 last:mb-0 leading-relaxed">{children}</p>,
          ul: ({ children }) => (
            <ul className="my-2 ml-5 list-disc space-y-1 text-text-heading marker:text-primary">
              {children}
            </ul>
          ),
          ol: ({ children }) => (
            <ol className="my-2 ml-5 list-decimal space-y-1 text-text-heading marker:font-semibold marker:text-primary">
              {children}
            </ol>
          ),
          li: ({ children }) => <li className="leading-relaxed pl-0.5">{children}</li>,
          strong: ({ children }) => <strong className="font-semibold text-text-heading">{children}</strong>,
          em: ({ children }) => <em className="italic text-text-body">{children}</em>,
          blockquote: ({ children }) => (
            <blockquote className="my-2.5 rounded-r-lg border-l-4 border-primary/50 bg-sky-50/50 px-3.5 py-2 text-[13.5px] text-text-body">
              {children}
            </blockquote>
          ),
          hr: () => <hr className="my-4 border-border-default" />,
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noreferrer"
              className="font-medium text-primary underline decoration-primary/30 underline-offset-2 hover:decoration-primary"
            >
              {children}
            </a>
          ),
          table: ({ children }) => (
            <div className="my-3 max-w-full overflow-x-auto rounded-xl border border-border-default bg-white shadow-sm">
              <table className="w-full min-w-[360px] border-collapse text-left text-[12px] sm:text-[13px]">
                {children}
              </table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-surface-subtle border-b border-border-default text-[10.5px] sm:text-[11px] font-semibold uppercase tracking-wide text-text-muted">
              {children}
            </thead>
          ),
          tbody: ({ children }) => <tbody className="divide-y divide-border-default">{children}</tbody>,
          tr: ({ children }) => <tr className="hover:bg-slate-50/80 transition-colors">{children}</tr>,
          th: ({ children }) => (
            <th className="px-2.5 py-2 sm:px-3.5 sm:py-2.5 font-semibold text-text-heading">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="px-2.5 py-2 sm:px-3.5 sm:py-2.5 align-top text-text-body">{children}</td>
          ),
          code: ({ inline, className, children, ...props }) => {
            const match = /language-(\w+)/.exec(className || '')
            const raw = String(children)
            const isBlock = !inline && (match || raw.includes('\n'))
            if (isBlock) {
              return <CodeBlock language={match?.[1]}>{children}</CodeBlock>
            }
            return (
              <code
                className="rounded bg-surface-subtle px-1.5 py-0.5 font-mono text-[12px] text-primary border border-border-default/80"
                {...props}
              >
                {children}
              </code>
            )
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}
