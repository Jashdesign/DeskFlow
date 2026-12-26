import {
  ArrowRight,
  BellRing,
  Building2,
  CheckCircle2,
  Globe,
  Inbox,
  Lock,
  MessageSquareText,
  ShieldCheck,
  Timer,
  UserPlus,
  Users,
  Workflow,
} from 'lucide-react';
import { Link } from 'react-router';

import { SiteLink } from '@/components/SiteLink';
import { Badge } from '@/components/ui/Badge';
import { buttonStyles } from '@/components/ui/styles';
import { staffHref } from '@/config/site';
import { useSite } from '@/config/site-context';

const FEATURES = [
  {
    icon: Inbox,
    title: 'One shared ticket queue',
    text: 'Track every request with a status, priority and category. Search, filter and assign tickets so nothing is answered twice or forgotten.',
  },
  {
    icon: Globe,
    title: 'A support portal for each company',
    text: 'Customers submit requests, follow the conversation, add files and close or reopen their tickets from your own portal.',
  },
  {
    icon: Lock,
    title: 'Internal notes',
    text: 'Discuss a ticket with your team right beside the customer conversation. Notes and their files are never shown to customers.',
  },
  {
    icon: Users,
    title: 'Roles for your team',
    text: 'Company Admins manage the team, categories and automation. Support Agents work the queue. Invite people by email.',
  },
  {
    icon: BellRing,
    title: 'Notifications that fit',
    text: 'In-app and email notifications for new tickets, replies, assignments and status changes, with per-person preferences.',
  },
  {
    icon: Workflow,
    title: 'Automation',
    text: 'Assign tickets by category, set first-response and resolution targets with escalation, remind waiting customers, and close resolved tickets automatically if you choose.',
  },
];

const STEPS = [
  {
    icon: Building2,
    title: 'Register your company',
    text: "Create your organization and its Company Admin account, then confirm your email address. You'll get a workspace name and a customer portal link.",
  },
  {
    icon: UserPlus,
    title: 'Set up your team',
    text: 'Invite Company Admins and Support Agents, create ticket categories, and turn on the automation you want.',
  },
  {
    icon: MessageSquareText,
    title: 'Start answering customers',
    text: 'Share your portal link. Customers open tickets there; your team replies, adds internal notes and resolves them in the staff app.',
  },
];

const STAFF_POINTS = [
  'Dashboard with current counts of open, waiting and unassigned tickets',
  'Ticket list with search and filters that stay in the link',
  'Public replies and internal notes with attachments',
  'Full change history for every ticket',
];

const CUSTOMER_POINTS = [
  'Submit a request without an account; confirm it by email',
  'Follow every ticket and reply from one place',
  'Attach screenshots, PDFs and documents',
  'Close a ticket when solved, or reopen it if it comes back',
];

export default function LandingPage() {
  const site = useSite();
  return (
    <>
      <title>DeskFlow · Customer support for your team</title>
      <section className="relative overflow-hidden bg-gradient-to-b from-brand-50 to-surface">
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-16 sm:px-6 lg:grid-cols-2 lg:py-24">
          <div>
            <Badge tone="brand">Helpdesk for support teams</Badge>
            <h1 className="mt-5 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">
              Customer support that stays organized
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-8 text-slate-600">
              DeskFlow gives your team one place for every customer request, a support portal your customers can use on
              their own, and automation that keeps assignments and response targets on track.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/register" className={buttonStyles('primary', 'lg')}>
                Register your company
                <ArrowRight className="size-4" aria-hidden />
              </Link>
              <SiteLink href={staffHref(site, '/login')} className={buttonStyles('secondary', 'lg')}>
                Staff sign in
              </SiteLink>
            </div>
          </div>
          <ProductSketch />
        </div>
      </section>

      <section id="features" className="scroll-mt-20 py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="max-w-2xl">
            <h2 className="text-3xl font-semibold tracking-tight text-slate-900">Everything a support team works with</h2>
            <p className="mt-3 text-slate-600">
              Built around how support actually happens: requests come in, someone owns them, the team talks it through, and
              the customer gets an answer.
            </p>
          </div>
          <ul className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <li key={title} className="rounded-xl border border-slate-200 bg-surface p-6 shadow-sm">
                <span className="flex size-10 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                  <Icon className="size-5" aria-hidden />
                </span>
                <h3 className="mt-4 font-semibold text-slate-900">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-slate-600">{text}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section id="how-it-works" className="scroll-mt-20 bg-slate-50 py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <h2 className="text-3xl font-semibold tracking-tight text-slate-900">How it works</h2>
          <ol className="mt-12 grid gap-8 md:grid-cols-3">
            {STEPS.map(({ icon: Icon, title, text }, index) => (
              <li key={title} className="relative">
                <div className="flex items-center gap-3">
                  <span className="flex size-10 items-center justify-center rounded-full bg-brand-600 text-sm font-semibold text-white">
                    {index + 1}
                  </span>
                  <Icon className="size-5 text-brand-600" aria-hidden />
                </div>
                <h3 className="mt-4 font-semibold text-slate-900">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-slate-600">{text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section id="use-cases" className="scroll-mt-20 py-20">
        <div className="mx-auto grid max-w-6xl gap-8 px-4 sm:px-6 lg:grid-cols-2">
          <UseCase
            icon={ShieldCheck}
            title="For your support team"
            text="Company Admins and Support Agents work in the staff app, with navigation that matches their role."
            points={STAFF_POINTS}
          />
          <UseCase
            icon={Timer}
            title="For your customers"
            text="Each company gets its own portal, so customers only ever see their own tickets and your team's public replies."
            points={CUSTOMER_POINTS}
          />
        </div>
      </section>

      <section className="px-4 pb-20 sm:px-6">
        <div className="mx-auto max-w-6xl rounded-2xl bg-brand-700 px-6 py-12 text-center sm:px-12 dark:bg-brand-600">
          <h2 className="text-2xl font-semibold text-white sm:text-3xl">Ready to set up your helpdesk?</h2>
          <p className="mx-auto mt-3 max-w-xl text-white/80">
            Registration takes a few minutes. You can invite your team as soon as your email is verified.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Link to="/register" className={buttonStyles('secondary', 'lg', 'border-transparent')}>
              Register your company
            </Link>
            <SiteLink href={staffHref(site, '/login')} className={buttonStyles('inverse', 'lg')}>
              Already registered? Sign in
            </SiteLink>
          </div>
        </div>
      </section>
    </>
  );
}

function UseCase({
  icon: Icon,
  title,
  text,
  points,
}: {
  icon: typeof ShieldCheck;
  title: string;
  text: string;
  points: string[];
}) {
  return (
    <div className="rounded-2xl border border-slate-200 p-8">
      <Icon className="size-6 text-brand-600" aria-hidden />
      <h3 className="mt-4 text-xl font-semibold text-slate-900">{title}</h3>
      <p className="mt-2 text-slate-600">{text}</p>
      <ul className="mt-6 space-y-3">
        {points.map((point) => (
          <li key={point} className="flex gap-3 text-sm text-slate-700">
            <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-500" aria-hidden />
            {point}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A decorative outline of the staff app. It contains no example data. */
function ProductSketch() {
  const rows = [
    { tone: 'blue', label: 'Open' },
    { tone: 'violet', label: 'In progress' },
    { tone: 'amber', label: 'Waiting on customer' },
    { tone: 'green', label: 'Resolved' },
  ] as const;
  return (
    <div aria-hidden className="rounded-2xl border border-slate-200 bg-surface p-4 shadow-xl shadow-brand-900/5">
      <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
        <span className="size-2.5 rounded-full bg-slate-200" />
        <span className="size-2.5 rounded-full bg-slate-200" />
        <span className="size-2.5 rounded-full bg-slate-200" />
        <span className="ml-3 h-2.5 w-32 rounded-full bg-slate-100" />
      </div>
      <div className="mt-4 grid grid-cols-[7rem_1fr] gap-4">
        <div className="space-y-2">
          {[0, 1, 2, 3, 4].map((item) => (
            <div key={item} className={`h-7 rounded-md ${item === 1 ? 'bg-brand-50' : 'bg-slate-50'}`} />
          ))}
        </div>
        <div className="space-y-3">
          {rows.map(({ tone, label }) => (
            <div key={label} className="flex items-center justify-between gap-3 rounded-lg border border-slate-100 p-3">
              <div className="flex-1 space-y-2">
                <div className="h-2.5 w-3/4 rounded-full bg-slate-200" />
                <div className="h-2 w-1/2 rounded-full bg-slate-100" />
              </div>
              <Badge tone={tone}>{label}</Badge>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
