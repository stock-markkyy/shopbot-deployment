import { Country } from './shopping';
import { Action, Arrow, Form, Submit, path } from './ui';

import { useState } from 'react';
import { Mark } from './showcase';

const symbols = {
  email: 'M2 5h20v14H2z M2 6l10 7 10-7',
  name: 'M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',
  lock: 'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3m-4 5v2',
  eye: 'M2 12Q12-3 22 12Q12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
};

function SymbolIcon({ icon }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
    <path d={symbols[icon]} />
  </svg>;
}

function AuthInput({ type = 'text', ...props }) {
  const [visible, setVisible] = useState(false);
  const password = type === 'password';
  return <div className="auth-input">
    <SymbolIcon icon={password ? 'lock' : type === 'email' ? 'email' : 'name'} />
    <input {...props} type={visible ? 'text' : type} />
    {password && <button type="button" aria-label={(visible ? 'Hide' : 'Show') + (props.name === 'confirm_password' ? ' confirmation password' : ' password')}
      aria-pressed={visible} onClick={() => setVisible(!visible)}><SymbolIcon icon="eye" /></button>}
  </div>;
}

function MemberPass({ reset }) {
  return <aside aria-hidden="true" className="art">
    <svg className="waves" viewBox="0 0 600 700" preserveAspectRatio="none">
      {Array.from({ length: 44 }, (_, i) => <path key={i}
        d={`M-5 ${190+i*4} C180 ${680-i*6} 430 ${20+i*3} 610 ${320+i*4}`}
        fill="none" stroke="currentColor" strokeWidth=".75" />)}
    </svg>
    <div className="scene">
      <div className="ticket"><span className="word"><span className="brand-mark" />Stock Markky</span>
        <SymbolIcon icon={reset ? 'lock' : 'name'} /><strong>MEMBER PASS</strong>
      </div>
      {['spotify', 'youtube', 'nordvpn'].map((brand, i) =>
        <div className={'badge b' + i} key={brand}><Mark brand={brand} uid={'pass-' + i} /></div>)}
    </div>
    <h2>Your digital<br /><span>essentials.</span></h2>
  </aside>;
}

function SigninPanel({ reset, children, labelledBy }) {
  return <div className="wrap login-area"><div className="login-grid">
    <MemberPass reset={reset} />
    <section className="card signin" aria-labelledby={labelledBy}>{children}</section>
  </div></div>;
}

function PasswordFields({ context }) {
  const { password_min, password_max } = context;
  return <>
    <label htmlFor="password">New password</label>
    <AuthInput id="password" name="password" type="password" autoComplete="new-password" minLength={password_min}
      maxLength={password_max} aria-describedby="password-note" required />
    <small className="subtext password-note" id="password-note">Use at least {password_min} characters.</small>
    <label htmlFor="confirm-password">Confirm password</label>
    <AuthInput id="confirm-password" name="confirm_password" type="password" autoComplete="new-password"
      minLength={password_min} maxLength={password_max} required />
  </>;
}

function CodeField({ id = 'code', title = 'Email code' }) {
  return <><label htmlFor={id}>{title}</label>
    <input id={id} className="otp" name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required /></>;
}

export const loginTitle = ({ signup, reset, code_signin }) => signup ? 'Create account'
  : reset ? 'Reset password' : code_signin ? 'Sign in with email code' : 'Sign in';

export function Login({ countries,suggested,signup, reset, code_signin, has_challenge, ready, password_ready, checkout_product, context }) {
  const heading = reset ? 'Forgot password?' : signup || code_signin ? loginTitle({ signup, reset, code_signin }) : 'Welcome back';
  const usesCode = signup || reset || code_signin;
  const sender = <Form action="/login/send" className="fields" csrf={context.csrf_token}>
    <input type="hidden" name="mode" value={signup ? 'signup' : reset ? 'reset' : 'signin'} />
    {signup && <><label htmlFor="name">Name</label><AuthInput id="name" name="name" autoComplete="name" maxLength={80} required /></>}
    <label htmlFor="email">Email address</label><AuthInput id="email" name="email" type="email" autoComplete={signup ? 'username' : 'email'}
      maxLength={254} placeholder="you@example.com" defaultValue={reset ? context.account?.email : undefined} required />
    {signup && <Country countries={countries} suggested={suggested} />}
    {signup && <PasswordFields context={context} />}<Submit wide variant={has_challenge ? 'secondary' : 'primary'}>Email me a code</Submit>
  </Form>;
  return <SigninPanel reset={reset} labelledBy="signin-title">

    {reset && <div className="auth-seal"><SymbolIcon icon="lock" /></div>}
    <h1 id="signin-title">{has_challenge && ready ? 'Check your email' : heading}</h1>
    {!usesCode && password_ready ? <>
      <p>Sign in to manage your orders and wallet.</p>
      <Form action="/login" className="fields" csrf={context.csrf_token}>
        <label htmlFor="email">Email address</label><AuthInput id="email" name="email" type="email" autoComplete="username" maxLength={254} placeholder="you@example.com" required />
        <div className="auth-label"><label htmlFor="password">Password</label><a href="/password/reset">Forgot password?</a></div><AuthInput id="password" name="password" type="password" autoComplete="current-password" maxLength={context.password_max} required />
        <Submit wide>Sign in</Submit>
      </Form>
      <div className="auth-end">New here? <a href="/signup">Create account</a></div>
      <div className="signin-options">
        <a className="text-link" href="/login/code">Use an email code <Arrow /></a>
      </div>
    </> : usesCode && ready ? has_challenge ? <>
      <p>Enter the six-digit code we sent to your inbox.</p>
      <Form action="/login/verify" className="fields" csrf={context.csrf_token}>
        <CodeField /><Submit wide>{signup || reset ? 'Verify and continue' : 'Verify and sign in'}</Submit>
      </Form>
      <details className="resend"><summary>Send a new code</summary>{sender}</details>
    </> : <>
      <p>{signup ? 'Set up your account, then verify your email.' : reset ? 'We’ll email you a code to set or reset your password.' : 'We’ll email you a one-time code to sign in.'}</p>
      {sender}
    </> : <>
      <p className="notice">{usesCode ? 'Email verification is unavailable while the shop is being set up.' : 'Sign-in is unavailable while the shop is being set up.'}</p>
      {signup && <Action href="/catalogue">Browse products</Action>}
    </>}
    <div className="login-help">{reset || code_signin || signup ? <a className="text-link" href="/login">Back to sign in <Arrow /></a>
      : checkout_product ? <a className="text-link" href={path('/checkout', checkout_product)}>Back to checkout <Arrow /></a>
        : <a className="text-link" href="/guest/orders">Find a guest order <Arrow /></a>}</div>
  </SigninPanel>;
}

export function SetPassword({ context }) {
  return <SigninPanel>
    <h1>Choose a password</h1>
    <Form action="/password/set" className="fields" csrf={context.csrf_token}><PasswordFields context={context} /><Submit wide>Save password</Submit></Form>
    <div className="login-help"><a className="text-link" href="/login">Back to sign in <Arrow /></a></div>
  </SigninPanel>;
}

export function GuestAccess({ ref_id, has_challenge, context }) {
  const access = path('/guest/orders', ref_id, '/access');
  const email = <Form action={access} className="fields" csrf={context.csrf_token}>
    <label htmlFor="order-email">Email address</label><AuthInput id="order-email" name="email" type="email" autoComplete="email" maxLength={254} required />
    <Submit wide variant={has_challenge ? 'secondary' : 'primary'}>Email me a code</Submit>
  </Form>;
  return <SigninPanel>
    <h1>{has_challenge ? 'Check your inbox' : 'Find your order'}</h1>
    {has_challenge ? <>
      <p>Enter the six-digit code sent to the email address you used at checkout.</p>
      <Form action={access} className="fields" csrf={context.csrf_token}>
        <CodeField id="order-code" title="Access code" /><Submit wide>Open order</Submit>
      </Form>
      <details className="resend"><summary>Send a new code</summary>{email}</details>
    </> : ref_id ? <><p>Enter the email address you used at checkout. We’ll send a code to open your order.</p>{email}</> : <>
      <p>Enter the order reference from your checkout email.</p>
      <Form action="/guest/orders" className="fields" csrf={context.csrf_token}>
        <label htmlFor="order-reference">Order reference</label>
        <input id="order-reference" name="ref_id" autoComplete="off" spellCheck={false} placeholder="GS-…" maxLength={35} required />
        <Submit wide>Continue</Submit>
      </Form>
    </>}
    <div className="login-help"><a className="text-link" href="/help">Get order help <Arrow /></a></div>
  </SigninPanel>;
}
