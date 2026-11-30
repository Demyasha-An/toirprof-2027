import { useEffect, useState, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';

import { ApiError } from '@/api/client';
import { Icon } from '@/components/ui/Icon';
import { FieldError } from '@/components/ui/Feedback';
import { Logo } from '@/components/layout/Logo';
import { useAuth } from '@/store/auth';
import { toast } from '@/store/ui';

import styles from './Login.module.css';

const DEMO_ACCOUNTS = [
  { email: 'admin@pmz.ru', role: 'Администратор' },
  { email: 'gromov@pmz.ru', role: 'Инженер' },
  { email: 'belov@pmz.ru', role: 'Мастер' },
  { email: 'ivanov@pmz.ru', role: 'Член бригады' },
];

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

interface FieldErrors {
  email?: string;
  password?: string;
}

export function LoginPage(): JSX.Element {
  const { login, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? '/';

  const [email, setEmail] = useState('admin@pmz.ru');
  const [password, setPassword] = useState('toirprof');
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [generalError, setGeneralError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (isAuthenticated) navigate(from, { replace: true });
  }, [isAuthenticated, from, navigate]);

  const validate = (): boolean => {
    const next: FieldErrors = {};
    if (!email.trim()) next.email = 'Укажите рабочий email';
    else if (!EMAIL_RE.test(email.trim())) next.email = 'Некорректный формат email';
    if (!password) next.password = 'Введите пароль';
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setGeneralError(null);
    if (!validate()) return;

    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate(from, { replace: true });
    } catch (error) {
      if (error instanceof ApiError) {
        const fieldErrors: FieldErrors = {};
        for (const item of error.fieldErrors) {
          if (item.field === 'email') fieldErrors.email = item.message;
          if (item.field === 'password') fieldErrors.password = item.message;
        }
        setErrors(fieldErrors);
        const isCredentials = error.code === 'INVALID_CREDENTIALS';
        setGeneralError(
          isCredentials
            ? 'Неверный email или пароль. Проверьте раскладку клавиатуры и Caps Lock.'
            : error.message,
        );
        toast.error(isCredentials ? 'Вход не выполнен' : error.title, error.message);
      } else {
        setGeneralError('Не удалось войти. Повторите попытку.');
        toast.error('Вход не выполнен', String(error));
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className={styles.page}>
      <section className={styles.aside} aria-label="О системе">
        <div className={styles.asideTop}>
          <Logo size={38} />
        </div>

        <div className={styles.asideBody}>
          <p className={styles.kicker}>Техническое обслуживание и ремонт</p>
          <h1 className={styles.headline}>
            Единая система ТОиР
            <span className={styles.headlineAccent}>для производственного парка</span>
          </h1>
          <p className={styles.lead}>
            Заявки, график планового обслуживания, простои и склад материалов — в одном контуре
            с ролевым доступом и обновлением в реальном времени.
          </p>

          <ul className={styles.features}>
            <li>
              <span className={styles.featureIcon}>
                <Icon name="activity" size={16} />
              </span>
              <span>
                <strong>Дашборд KPI</strong> — 6 показателей, тренды, простой и выполнение ТО
              </span>
            </li>
            <li>
              <span className={styles.featureIcon}>
                <Icon name="calendar" size={16} />
              </span>
              <span>
                <strong>График ТО</strong> — планы, назначение бригад, контроль просрочек
              </span>
            </li>
            <li>
              <span className={styles.featureIcon}>
                <Icon name="shield" size={16} />
              </span>
              <span>
                <strong>Роли и цеха</strong> — мастер видит только свой цех, действия — по RBAC
              </span>
            </li>
          </ul>
        </div>

        <p className={styles.asideFooter}>
          ТОиР-Проф 2027 · версия API 0.1.0 · демонстрационный контур
        </p>
      </section>

      <section className={styles.formSide}>
        <div className={styles.formCard}>
          <div className={styles.formHead}>
            <h2 className={styles.formTitle}>Вход в систему</h2>
            <p className={styles.formHint}>
              Используйте рабочую учётную запись. Все действия фиксируются в журнале операций.
            </p>
          </div>

          {generalError && (
            <div className={styles.alert} role="alert">
              <Icon name="alert" size={16} />
              <span>{generalError}</span>
            </div>
          )}

          <form className={styles.form} onSubmit={handleSubmit} noValidate>
            <div className="field">
              <label className="field__label" htmlFor="login-email">
                Email
              </label>
              <input
                id="login-email"
                type="email"
                autoComplete="username"
                className={['input', errors.email ? 'input--invalid' : ''].filter(Boolean).join(' ')}
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value);
                  if (errors.email) setErrors((prev) => ({ ...prev, email: undefined }));
                }}
                aria-invalid={Boolean(errors.email)}
                aria-describedby={errors.email ? 'login-email-error' : undefined}
                placeholder="name@pmz.ru"
                disabled={submitting}
                autoFocus
              />
              <span id="login-email-error">
                <FieldError message={errors.email} />
              </span>
            </div>

            <div className="field">
              <label className="field__label" htmlFor="login-password">
                Пароль
              </label>
              <div className={styles.passwordWrap}>
                <input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  className={['input', errors.password ? 'input--invalid' : '']
                    .filter(Boolean)
                    .join(' ')}
                  value={password}
                  onChange={(event) => {
                    setPassword(event.target.value);
                    if (errors.password) setErrors((prev) => ({ ...prev, password: undefined }));
                  }}
                  aria-invalid={Boolean(errors.password)}
                  aria-describedby={errors.password ? 'login-password-error' : undefined}
                  placeholder="••••••••"
                  disabled={submitting}
                />
                <button
                  type="button"
                  className={styles.passwordToggle}
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? 'Скрыть пароль' : 'Показать пароль'}
                  tabIndex={-1}
                >
                  <Icon name={showPassword ? 'eye-off' : 'eye'} size={15} />
                </button>
              </div>
              <span id="login-password-error">
                <FieldError message={errors.password} />
              </span>
            </div>

            <button type="submit" className={['btn btn--primary', styles.submit].join(' ')} disabled={submitting}>
              {submitting ? (
                <>
                  <span className="btn__spinner" aria-hidden="true" />
                  Проверяем учётные данные…
                </>
              ) : (
                <>
                  Войти
                  <Icon name="chevron-right" size={16} />
                </>
              )}
            </button>
          </form>

          <div className={styles.demo}>
            <p className={styles.demoTitle}>Демонстрационные учётные записи</p>
            <div className={styles.demoList}>
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.email}
                  type="button"
                  className={styles.demoChip}
                  onClick={() => {
                    setEmail(account.email);
                    setPassword('toirprof');
                    setErrors({});
                    setGeneralError(null);
                  }}
                >
                  <span className={styles.demoRole}>{account.role}</span>
                  <span className={styles.demoEmail}>{account.email}</span>
                </button>
              ))}
            </div>
            <p className={styles.demoHint}>Пароль всех демо-учёток: toirprof</p>
          </div>
        </div>
      </section>
    </div>
  );
}
