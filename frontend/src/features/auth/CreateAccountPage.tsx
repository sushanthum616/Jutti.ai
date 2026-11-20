import { useState } from 'react';
import { Link } from 'react-router-dom';
import PublicHeader from '../public/PublicHeader';
import './login.css';

const invitationRequest =
  'Please invite me to RestroPilot and link my account to our restaurant. Let me know when I can sign in.';

export default function CreateAccountPage() {
  const [message, setMessage] = useState('');
  async function copyRequest() {
    try {
      await navigator.clipboard.writeText(invitationRequest);
      setMessage('Copied. Send the request to your restaurant administrator.');
    } catch {
      setMessage(
        'Select the request above and copy it to send to your administrator.',
      );
    }
  }
  return (
    <div className="login-page">
      <PublicHeader />
      <main className="account-dashboard">
        <h1>Create your restaurant account</h1>
        <section className="account-panel">
          <h2>Already have an invitation?</h2>
          <p>
            Open your invitation email and follow its instructions. Use the
            invited account to sign in and finish setting up your password.
          </p>
          <Link className="button primary" to="/login">
            Continue to sign in
          </Link>
        </section>
        <section className="account-panel">
          <h2>Get an invitation</h2>
          <p>
            Your restaurant administrator creates your account and assigns your
            restaurant. Send them this request through your usual team channel.
          </p>
          <blockquote>{invitationRequest}</blockquote>
          <button className="button" onClick={() => void copyRequest()}>
            Copy invitation request
          </button>
          <p role="status">{message}</p>
        </section>
      </main>
    </div>
  );
}
