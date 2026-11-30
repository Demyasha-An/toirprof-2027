import { useQuery } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { equipment, references, schedule, workOrders } from '@/api/endpoints';
import { liveStatusLabel } from '@/api/sse';
import { Icon } from '@/components/ui/Icon';
import { Spinner } from '@/components/ui/Loading';
import { ROLE_LABELS } from '@/lib/constants';
import { useClickOutside, useDebouncedValue } from '@/lib/hooks';
import { formatDate, initials, relativeTime, shortName } from '@/lib/format';
import { useOnlineStatus } from '@/lib/network';
import { matchesSearch, searchTargetHref } from '@/lib/search';
import { useAuth } from '@/store/auth';
import { retryLiveConnection, useLiveUpdates } from '@/store/live';
import { useLiveStatus, useUi } from '@/store/ui';

import { Logo } from './Logo';

import styles from './Topbar.module.css';

// ---------------------------------------------------------------------------
// Индикатор соединения SSE
// ---------------------------------------------------------------------------

const LIVE_META = {
  open: { label: 'Реальное время', tone: styles.liveOpen },
  connecting: { label: 'Подключение…', tone: styles.livePending },
  reconnecting: { label: 'Переподключение…', tone: styles.livePending },
  polling: { label: 'Резервный опрос', tone: styles.liveFallback },
  offline: { label: 'Нет связи', tone: styles.liveOffline },
  idle: { label: 'Не подключено', tone: styles.liveIdle },
} as const;

function LiveIndicator(): JSX.Element {
  const { status, detail } = useLiveStatus();
  const lastEventAt = useUi((snapshot) => snapshot.lastEventAt);
  const meta = LIVE_META[status];

  return (
    <button
      type="button"
      className={[styles.live, meta.tone].join(' ')}
      onClick={retryLiveConnection}
      title={`${liveStatusLabel(status)}${detail ? ` — ${detail}` : ''}. ${
        lastEventAt ? `Последнее событие: ${relativeTime(lastEventAt)}. ` : ''
      }Нажмите, чтобы переподключиться.`}
      aria-label={`Статус соединения: ${liveStatusLabel(status)}`}
    >
      <span className={styles.liveDot} aria-hidden="true" />
      <span className={styles.liveLabel}>{meta.label}</span>
    </button>
  );
}

// ---------------------------------------------------------------------------
// Глобальный поиск
// ---------------------------------------------------------------------------

function GlobalSearch(): JSX.Element {
  const [value, setValue] = useState('');
  const [open, setOpen] = useState(false);
  const debounced = useDebouncedValue(value, 300);
  const term = debounced.trim();
  const enabled = term.length >= 2;
  const online = useOnlineStatus();
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const wrapRef = useClickOutside<HTMLDivElement>(() => setOpen(false), open);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        inputRef.current?.focus();
        setOpen(true);
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, []);

  const equipmentQuery = useQuery({
    queryKey: ['search', 'equipment', term],
    queryFn: () => equipment.list({ search: term, pageSize: 5, includeRetired: true }),
    enabled,
    staleTime: 60_000,
    retry: false,
  });

  const ordersQuery = useQuery({
    queryKey: ['search', 'orders', term],
    queryFn: () => workOrders.list({ search: term, pageSize: 5 }),
    enabled,
    staleTime: 60_000,
    retry: false,
  });

  // ФИО мастера: лёгкий справочник /api/users/select доступен любой роли.
  // API ищет по одному вхождению, поэтому отправляем первое слово (обычно
  // фамилию), а полное ФИО проверяем на клиенте.
  const apiMasterTerm = term.split(/\s+/)[0] ?? term;
  const mastersQuery = useQuery({
    queryKey: ['search', 'masters', apiMasterTerm],
    queryFn: () => references.usersSelect({ search: apiMasterTerm, role: 'master' }),
    enabled,
    staleTime: 60_000,
    retry: false,
  });

  const equipmentItems = equipmentQuery.data?.items ?? [];
  const orderItems = ordersQuery.data?.items ?? [];
  const masterItems = (mastersQuery.data ?? [])
    .filter((item) => matchesSearch(term, [item.label]))
    .slice(0, 5);
  const loading =
    enabled && online && (equipmentQuery.isFetching || ordersQuery.isFetching || mastersQuery.isFetching);
  const failed =
    enabled && online && !loading && (equipmentQuery.isError || ordersQuery.isError || mastersQuery.isError);
  const empty =
    enabled && online && !loading && !failed && equipmentItems.length === 0 && orderItems.length === 0 && masterItems.length === 0;
  const showPanel = open && enabled;

  const go = (path: string) => {
    setOpen(false);
    setValue('');
    inputRef.current?.blur();
    navigate(path);
  };

  const retrySearch = () => {
    void equipmentQuery.refetch();
    void ordersQuery.refetch();
    void mastersQuery.refetch();
  };

  return (
    <div className={styles.searchWrap} ref={wrapRef}>
      <label className={styles.search}>
        <Icon name="search" size={16} />
        <input
          ref={inputRef}
          type="search"
          className={styles.searchInput}
          placeholder="Оборудование, заявки, ФИО мастера…"
          value={value}
          onChange={(event) => {
            setValue(event.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          aria-label="Глобальный поиск"
        />
        <kbd className={styles.kbd}>Ctrl K</kbd>
      </label>

      {showPanel && (
        <div className={styles.searchPanel} role="listbox" aria-label="Результаты поиска">
          {loading && (
            <div className={styles.searchLoading}>
              <Spinner size={14} label="Ищем…" />
            </div>
          )}

          {!online && (
            <p className={styles.searchEmpty}>
              Нет подключения к сети — поиск недоступен. Проверьте соединение и повторите.
            </p>
          )}

          {failed && (
            <>
              <p className={styles.searchEmpty}>Не удалось выполнить поиск. Попробуйте ещё раз.</p>
              <button type="button" className={styles.searchAll} onClick={retrySearch}>
                Повторить поиск
                <Icon name="refresh" size={13} />
              </button>
            </>
          )}

          {empty && <p className={styles.searchEmpty}>Ничего не найдено по запросу «{term}»</p>}

          {equipmentItems.length > 0 && (
            <div className={styles.searchGroup}>
              <p className={styles.searchGroupTitle}>Оборудование</p>
              {equipmentItems.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={styles.searchItem}
                  onClick={() => go(searchTargetHref({ kind: 'equipment', id: item.id }))}
                >
                  <span className={styles.searchItemIcon}>
                    <Icon name="equipment" size={15} />
                  </span>
                  <span className={styles.searchItemText}>
                    <span className={styles.searchItemTitle}>{item.name}</span>
                    <span className={styles.searchItemSub}>
                      {item.inventoryNumber} · {item.workshopName ?? '—'}
                    </span>
                  </span>
                  <span className={styles.searchItemBadge}>{item.status}</span>
                </button>
              ))}
            </div>
          )}

          {orderItems.length > 0 && (
            <div className={styles.searchGroup}>
              <p className={styles.searchGroupTitle}>Заявки</p>
              {orderItems.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={styles.searchItem}
                  onClick={() => go(searchTargetHref({ kind: 'workOrder', id: item.id }))}
                >
                  <span className={styles.searchItemIcon}>
                    <Icon name="orders" size={15} />
                  </span>
                  <span className={styles.searchItemText}>
                    <span className={styles.searchItemTitle}>{item.title}</span>
                    <span className={styles.searchItemSub}>
                      {item.number} · {item.equipmentName ?? '—'}
                    </span>
                  </span>
                  <span className={styles.searchItemBadge}>{item.status}</span>
                </button>
              ))}
            </div>
          )}

          {masterItems.length > 0 && (
            <div className={styles.searchGroup}>
              <p className={styles.searchGroupTitle}>Мастера</p>
              {masterItems.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={styles.searchItem}
                  onClick={() => go(searchTargetHref({ kind: 'master', name: item.label }))}
                >
                  <span className={styles.searchItemIcon}>
                    <Icon name="users" size={15} />
                  </span>
                  <span className={styles.searchItemText}>
                    <span className={styles.searchItemTitle}>{item.label}</span>
                    <span className={styles.searchItemSub}>
                      {ROLE_LABELS[item.extra ?? ''] ?? 'Мастер'} · открыть учётную запись
                    </span>
                  </span>
                  <span className={styles.searchItemBadge}>мастер</span>
                </button>
              ))}
            </div>
          )}

          {enabled && !failed && (
            <>
              <button
                type="button"
                className={styles.searchAll}
                onClick={() => go(`/work-orders?search=${encodeURIComponent(term)}`)}
              >
                Все результаты по «{term}» в заявках
                <Icon name="chevron-right" size={13} />
              </button>
              {(equipmentItems.length > 0 || (equipmentQuery.data?.total ?? 0) > 0) && (
                <button
                  type="button"
                  className={styles.searchAll}
                  onClick={() => go(`/equipment?search=${encodeURIComponent(term)}`)}
                >
                  Все результаты по «{term}» в оборудовании
                  <Icon name="chevron-right" size={13} />
                </button>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Уведомления
// ---------------------------------------------------------------------------

function Notifications(): JSX.Element {
  const [open, setOpen] = useState(false);
  const ref = useClickOutside<HTMLDivElement>(() => setOpen(false), open);
  const navigate = useNavigate();

  const { data, isFetching } = useQuery({
    queryKey: ['notifications', 'overdue'],
    queryFn: () => schedule.overdue(),
    staleTime: 60_000,
    refetchInterval: 120_000,
    retry: false,
  });

  const items = data ?? [];
  const count = items.length;

  return (
    <div className={styles.menuWrap} ref={ref}>
      <button
        type="button"
        className={styles.iconButton}
        onClick={() => setOpen((value) => !value)}
        aria-label={`Уведомления: ${count} просроченных записей ТО`}
        aria-expanded={open}
        title="Уведомления"
      >
        <Icon name="bell" size={18} />
        {count > 0 && <span className={styles.badge}>{count > 99 ? '99+' : count}</span>}
        {isFetching && count === 0 && <span className={styles.badgeDot} aria-hidden="true" />}
      </button>

      {open && (
        <div className={styles.panel} role="dialog" aria-label="Уведомления">
          <div className={styles.panelHead}>
            <span className={styles.panelTitle}>Нарушения графика ТО</span>
            <span className={styles.panelCount}>{count}</span>
          </div>

          {count === 0 ? (
            <p className={styles.panelEmpty}>Просроченных работ нет — график выполняется в срок.</p>
          ) : (
            <ul className={styles.notifyList}>
              {items.slice(0, 5).map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    className={styles.notifyItem}
                    onClick={() => {
                      setOpen(false);
                      navigate('/schedule?status=Просрочено');
                    }}
                  >
                    <span className={styles.notifyIcon}>
                      <Icon name="alert" size={14} />
                    </span>
                    <span className={styles.notifyText}>
                      <span className={styles.notifyTitle}>
                        {item.equipmentName ?? 'Оборудование'} — {item.maintenanceTypeName ?? 'ТО'}
                      </span>
                      <span className={styles.notifySub}>
                        План {formatDate(item.plannedDate)} · {item.workshopName ?? '—'}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}

          <button
            type="button"
            className={styles.panelFooter}
            onClick={() => {
              setOpen(false);
              navigate('/schedule?status=Просрочено');
            }}
          >
            Открыть график ТО
            <Icon name="chevron-right" size={13} />
          </button>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Профиль с меню выхода
// ---------------------------------------------------------------------------

function ProfileMenu(): JSX.Element {
  const [open, setOpen] = useState(false);
  const ref = useClickOutside<HTMLDivElement>(() => setOpen(false), open);
  const { user, logout } = useAuth();

  return (
    <div className={styles.menuWrap} ref={ref}>
      <button
        type="button"
        className={styles.profile}
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label="Меню профиля"
      >
        <span className={styles.avatar}>{initials(user?.fullName)}</span>
        <span className={styles.profileText}>
          <span className={styles.profileName}>{shortName(user?.fullName)}</span>
          <span className={styles.profileRole}>{user?.roleName ?? '—'}</span>
        </span>
        <Icon name="chevron-down" size={14} />
      </button>

      {open && (
        <div className={styles.panel} role="menu" aria-label="Профиль">
          <div className={styles.profileHead}>
            <span className={styles.avatarLarge}>{initials(user?.fullName)}</span>
            <div className={styles.profileHeadText}>
              <span className={styles.profileName}>{user?.fullName ?? '—'}</span>
              <span className={styles.profileEmail}>{user?.email ?? ''}</span>
            </div>
          </div>

          <dl className={styles.profileMeta}>
            <div>
              <dt>Роль</dt>
              <dd>{user?.roleName ?? '—'}</dd>
            </div>
            <div>
              <dt>Цех</dt>
              <dd>{user?.workshopName ?? 'все цеха'}</dd>
            </div>
            <div>
              <dt>Бригады</dt>
              <dd>{user?.crews.length ? user.crews.join(', ') : '—'}</dd>
            </div>
          </dl>

          <Link to="/users" className={styles.panelLink} onClick={() => setOpen(false)}>
            <Icon name="users" size={15} />
            Пользователи и роли
          </Link>

          <button
            type="button"
            className={styles.logout}
            role="menuitem"
            onClick={() => {
              setOpen(false);
              logout('Вы вышли из системы.');
            }}
          >
            <Icon name="logout" size={15} />
            Выйти из системы
          </button>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Верхняя панель
// ---------------------------------------------------------------------------

export function Topbar({ onOpenMobileNav }: { onOpenMobileNav: () => void }): JSX.Element {
  useLiveUpdates();

  return (
    <header className={styles.topbar}>
      <button
        type="button"
        className={styles.menuButton}
        onClick={onOpenMobileNav}
        aria-label="Открыть меню"
      >
        <Icon name="menu" size={20} />
      </button>

      <Link to="/" className={styles.logoLink} aria-label="ТОиР-Проф — на дашборд">
        <Logo size={28} className={styles.logoFull} />
        <Logo size={28} compact withText={false} className={styles.logoCompact} />
      </Link>

      <GlobalSearch />

      <div className={styles.right}>
        <LiveIndicator />
        <Notifications />
        <ProfileMenu />
      </div>
    </header>
  );
}
