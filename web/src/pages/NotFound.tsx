import { Link } from 'react-router-dom';

import { Icon } from '@/components/ui/Icon';

import styles from './NotFound.module.css';

export function NotFoundPage(): JSX.Element {
  return (
    <div className={styles.wrap}>
      <p className={styles.code}>404</p>
      <h1 className={styles.title}>Страница не найдена</h1>
      <p className={styles.text}>
        Возможно, адрес изменился или раздел ещё не реализован. Вернитесь на дашборд — данные и
        состояние сессии сохранены.
      </p>
      <div className={styles.actions}>
        <Link to="/" className="btn btn--primary">
          <Icon name="dashboard" size={15} />
          На дашборд
        </Link>
        <Link to="/work-orders" className="btn">
          <Icon name="orders" size={15} />
          К заявкам
        </Link>
      </div>
    </div>
  );
}
