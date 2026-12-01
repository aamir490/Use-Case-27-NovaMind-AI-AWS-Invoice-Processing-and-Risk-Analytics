import { useState } from 'react'
import { Link } from 'react-router-dom'
import { branding } from '../config/branding'
import { useTheme } from '../hooks/useTheme'

const features = [
  ['01', 'Document intelligence', 'Extract vendor, invoice, amount and line-item evidence from supported single-page PDFs and images.'],
  ['02', 'GST insights', 'Inspect extracted GST components and GSTIN checksums, with evidence limitations clearly stated.'],
  ['03', 'Financial reconciliation', 'Compare explicit totals, taxes and adjustments without inventing missing amounts.'],
  ['04', 'Risk intelligence', 'Separate deterministic risk signals from unconfirmed AI observations.'],
  ['05', 'Financial analytics', 'Explore invoice counts, vendor risk and separate INR and USD totals.'],
  ['06', 'AI & operations', 'Ask read-only invoice questions and monitor aggregate operational metrics with authorized access.'],
]
const fields = [
  ['Vendor', 'Demo Supplier Pvt. Ltd.'], ['Invoice number', 'DEMO-001'],
  ['GSTIN (sample)', '27ZZZCT0001Z1Z6'], ['Total GST', '₹720.00'],
  ['Grand total', '₹4,720.00'], ['Extraction review', 'Human review required'],
]
const steps = ['Upload', 'Extract', 'Analyze', 'Reconcile', 'Review']

function ScanDemo() {
  const [paused, setPaused] = useState(false)
  return <section className={`nm-scan ${paused ? 'nm-paused' : ''}`} aria-label="Illustrative invoice scanning demonstration">
    <div className="nm-scan-head"><span className="nm-eyebrow"><span className="nm-dot" /> Interactive demo</span><button type="button" className="nm-small" onClick={() => setPaused(v => !v)} aria-pressed={paused}>{paused ? 'Resume' : 'Pause'} animation</button></div>
    <div className="nm-scan-grid">
      <div className="nm-paper-wrap"><div className="nm-paper">
        <div className="nm-paper-head"><strong>INVOICE</strong><span>DEMO-001</span></div>
        <p className="nm-paper-label">BILL FROM</p><strong>Demo Supplier Pvt. Ltd.</strong><p>Nashik, Maharashtra · India</p><p>GSTIN 27ZZZCT0001Z1Z6</p>
        <table><thead><tr><th>Item</th><th>Qty</th><th>Amount</th></tr></thead><tbody><tr><td>USB keyboard</td><td>2</td><td>1,500</td></tr><tr><td>USB mouse</td><td>3</td><td>1,500</td></tr><tr><td>USB hub</td><td>1</td><td>1,000</td></tr></tbody></table>
        <dl><div><dt>Subtotal</dt><dd>₹4,000</dd></div><div><dt>CGST 9%</dt><dd>₹360</dd></div><div><dt>SGST 9%</dt><dd>₹360</dd></div><div className="nm-paper-total"><dt>Total</dt><dd>₹4,720</dd></div></dl>
        <p className="nm-paper-label">SAMPLE DOCUMENT · NOT FOR PAYMENT</p><div className="nm-beam" aria-hidden="true" />
      </div></div>
      <div className="nm-fields">{fields.map(([label, value], i) => <div key={label} className={`nm-field nm-field-${i}`}><span>{label}</span><strong>{value}</strong></div>)}</div>
    </div>
    <div className="nm-progress" aria-hidden="true"><i /></div><div className="nm-scan-foot"><span>12-second visual loop</span><span>Sample data · No AWS calls</span></div>
  </section>
}
export default function LandingPage() {
  const { theme, toggleTheme } = useTheme()
  return <main className="nm-public">
    <nav className="nm-nav nm-container"><Link to="/" className="nm-brand-link"><img src="/branding/novamind-logo.png" alt="NovaMind AI — Built By Aamir" /><span>{branding.product}<small>Invoice & GST intelligence</small></span></Link><div className="nm-nav-links"><a href="#features">Features</a><a href="#architecture">Architecture</a><button type="button" className="nm-small" onClick={toggleTheme}>{theme === 'dark' ? 'Light' : 'Dark'} mode</button><Link to="/login" className="nm-cta">Sign in <span aria-hidden="true">↗</span></Link></div></nav>
    <section className="nm-hero nm-container"><div className="nm-hero-copy"><p className="nm-eyebrow">{branding.poweredBy}</p><p className="nm-hero-brand">{branding.product}</p><h1>Invoices in.<br /><em>Clarity out.</em></h1><p className="nm-subtitle">{branding.subtitleProduct}</p><p className="nm-copy">Transform invoice documents into structured financial evidence, GST insights and explainable risk signals — with a human in control.</p><div className="nm-actions"><Link to="/login" className="nm-cta">Open workspace <span aria-hidden="true">↗</span></Link><a className="nm-outline" href="#features">Explore platform</a></div><div className="nm-credit"><span /> <strong>{branding.builder}</strong><small>{branding.subtitle}</small></div></div><ScanDemo /></section>
    <section className="nm-container nm-section" id="features"><p className="nm-eyebrow">Designed for financial intelligence</p><h2>From a document to a decision.</h2><div className="nm-feature-grid">{features.map(([n,title,desc]) => <article className="nm-feature" key={n}><span>{n}</span><h3>{title}</h3><p>{desc}</p></article>)}</div></section>
    <section className="nm-container nm-section" id="architecture"><p className="nm-eyebrow">AWS-powered workflow</p><h2>Every stage, connected.</h2><div className="nm-workflow">{steps.map((step,i) => <div key={step}><span>0{i+1}</span><strong>{step}</strong></div>)}</div><p className="nm-copy">Cognito · API Gateway · S3 · SQS · Step Functions · Lambda · Amazon Bedrock (Nova) · DynamoDB · EventBridge · SNS</p><p className="nm-copy">GST checks are evidence signals, not legal compliance decisions. Extraction verification does not approve payment.</p></section>
    <footer className="nm-container nm-footer"><div><strong>{branding.product} · {branding.builder}</strong><p>{branding.poweredBy}</p></div><div><a href={branding.links.github} target="_blank" rel="noopener noreferrer">GitHub ↗</a><a href={branding.links.linkedin} target="_blank" rel="noopener noreferrer">LinkedIn ↗</a></div></footer>
  </main>
}
