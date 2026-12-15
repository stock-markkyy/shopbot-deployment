import { Action, Arrow, Form, Submit, path } from './ui';

function SigninPanel({ intro, detail, children, labelledBy }) {
  return <div className="wrap login-area"><div className="login-grid">
    <aside className="login-context"><span className="brand-mark" aria-hidden="true" /><h2>{intro}</h2><p>{detail}</p></aside>
    <section className="card signin" aria-labelledby={labelledBy}>{children}</section>
  </div></div>;
}

function PasswordFields({ context }) {
  const { password_min, password_max } = context;
  return <>
    <label htmlFor="password">New password</label>
    <input id="password" name="password" type="password" autoComplete="new-password" minLength={password_min}
      maxLength={password_max} aria-describedby="password-note" required />
    <small className="subtext password-note" id="password-note">Use at least {password_min} characters.</small>
    <label htmlFor="confirm-password">Confirm password</label>
    <input id="confirm-password" name="confirm_password" type="password" autoComplete="new-password"
      minLength={password_min} maxLength={password_max} required />
  </>;
}

function CodeField({ id = 'code', title = 'Email code' }) {
  return <><label htmlFor={id}>{title}</label>
    <input id={id} className="otp" name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required /></>;
}

export const loginTitle = ({ signup, reset, code_signin }) => signup ? 'Create account'
  : reset ? 'Reset password' : code_signin ? 'Sign in with email code' : 'Sign in';

export function Login({ signup, reset, code_signin, has_challenge, ready, password_ready, checkout_product, context }) {
  const heading = loginTitle({ signup, reset, code_signin });
  const usesCode = signup || reset || code_signin;
  const sender = <Form action="/login/send" className="fields" csrf={context.csrf_token}>
    <input type="hidden" name="mode" value={signup ? 'signup' : reset ? 'reset' : 'signin'} />
    {signup && <><label htmlFor="name">Name</label><input id="name" name="name" autoComplete="name" maxLength={80} required /></>}
    <label htmlFor="email">Email address</label><input id="email" name="email" type="email" autoComplete={signup ? 'username' : 'email'}
      maxLength={254} placeholder="you@example.com" defaultValue={reset ? context.account?.email : undefined} required />
    {signup && <PasswordFields context={context} />}<Submit wide variant={has_challenge ? 'secondary' : 'primary'}>Email me a code</Submit>
  </Form>;
  return <SigninPanel intro={signup ? 'Your shop account, all in one place.' : reset ? 'Let’s get you back in.' : `Welcome back to ${context.shop_name}.`}
    detail={reset ? 'Use the email address on your shop account to choose a new password.' : 'Keep track of purchases and connect your Telegram wallet when you’re ready.'}
    labelledBy="signin-title">
    {!reset && <nav className="account-tabs" aria-label="Account options">
      <a href="/login" aria-current={!signup ? 'page' : undefined}>Sign in</a>
      <a href="/signup" aria-current={signup ? 'page' : undefined}>Create account</a>
    </nav>}
    <h1 id="signin-title">{has_challenge && ready ? 'Check your email' : heading}</h1>
    {!usesCode && password_ready ? <>
      <p>Enter your email and password to open your account.</p>
      <Form action="/login" className="fields" csrf={context.csrf_token}>
        <label htmlFor="email">Email address</label><input id="email" name="email" type="email" autoComplete="username" maxLength={254} placeholder="you@example.com" required />
        <label htmlFor="password">Password</label><input id="password" name="password" type="password" autoComplete="current-password" maxLength={context.password_max} required />
        <Submit wide>Sign in</Submit>
      </Form>
      <div className="signin-options"><a className="text-link" href="/password/reset">Forgot password?</a>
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
    <div className="login-help">{reset || code_signin ? <a className="text-link" href="/login">Back to sign in <Arrow /></a>
      : checkout_product ? <a className="text-link" href={path('/checkout', checkout_product)}>Back to checkout <Arrow /></a>
        : <a className="text-link" href="/guest/orders">Find a guest order <Arrow /></a>}</div>
  </SigninPanel>;
}

export function SetPassword({ context }) {
  return <SigninPanel intro="Your email is verified." detail="Use your email address and new password when you next sign in.">
    <h1>Choose a password</h1>
    <Form action="/password/set" className="fields" csrf={context.csrf_token}><PasswordFields context={context} /><Submit wide>Save password</Submit></Form>
    <div className="login-help"><a className="text-link" href="/login">Back to sign in <Arrow /></a></div>
  </SigninPanel>;
}

export function GuestAccess({ ref_id, has_challenge, context }) {
  const access = path('/guest/orders', ref_id, '/access');
  const email = <Form action={access} className="fields" csrf={context.csrf_token}>
    <label htmlFor="order-email">Email address</label><input id="order-email" name="email" type="email" autoComplete="email" maxLength={254} required />
    <Submit wide variant={has_challenge ? 'secondary' : 'primary'}>Email me a code</Submit>
  </Form>;
  return <SigninPanel intro="Pick up where you left off." detail="Find your guest receipt, check your payment, or open your delivery.">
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
