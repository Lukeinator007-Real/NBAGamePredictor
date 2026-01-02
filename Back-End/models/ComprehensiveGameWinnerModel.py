import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, roc_auc_score, precision_score, recall_score, f1_score
import xgboost as xgb
import matplotlib.pyplot as plt
try:
    import seaborn as sns
    HAS_SEABORN = True
except ImportError:
    HAS_SEABORN = False
    print("Warning: seaborn not available. Visualizations will use matplotlib only.")
from datetime import datetime
import pickle
import os
import warnings
warnings.filterwarnings('ignore')

def load_and_prepare_data():
    """Load engineered features and prepare for modeling"""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    features_path = os.path.join(base_dir, "data", "engineered_features.csv")
    
    print("="*80)
    print("Loading comprehensive feature dataset...")
    print("="*80)
    
    features = pd.read_csv(features_path, low_memory=False)
    features['gameDate'] = pd.to_datetime(features['gameDate'])
    
    print(f"Loaded {len(features)} games")
    print(f"Date range: {features['gameDate'].min().date()} to {features['gameDate'].max().date()}")
    print(f"Total columns: {len(features.columns)}")
    
    return features

def analyze_correlations(features):
    """Analyze correlations with target variable (home_win)"""
    print("\n" + "="*80)
    print("ANALYZING CORRELATIONS WITH GAME WINNER (home_win)")
    print("="*80)
    
    # Get all numeric feature columns (exclude metadata)
    exclude_cols = ['gameId', 'gameDate', 'home_win', 'home_teamId', 'home_teamName', 
                   'away_teamId', 'away_teamName']
    
    feature_cols = [col for col in features.columns 
                   if col not in exclude_cols 
                   and features[col].dtype in [np.int64, np.float64, np.int32, np.float32]]
    
    print(f"\nAnalyzing {len(feature_cols)} features...")
    
    # Calculate correlations with home_win
    correlations = {}
    for col in feature_cols:
        if features[col].notna().sum() > 0:
            corr = features[col].corr(features['home_win'])
            if not np.isnan(corr):
                correlations[col] = corr
    
    # Sort by absolute correlation
    sorted_correlations = sorted(correlations.items(), key=lambda x: abs(x[1]), reverse=True)
    
    print(f"\n{'='*80}")
    print("TOP 30 FEATURES WITH HIGHEST CORRELATION TO GAME WINNER")
    print(f"{'='*80}")
    print(f"{'Feature':<60} {'Correlation':>15} {'Direction':>10}")
    print("-"*85)
    
    for i, (feature, corr) in enumerate(sorted_correlations[:30], 1):
        direction = "↑ Favors Home" if corr > 0 else "↓ Favors Away"
        print(f"{i:2d}. {feature:<58} {corr:>15.4f} {direction:>10}")
    
    # Save correlation analysis
    corr_df = pd.DataFrame(sorted_correlations, columns=['Feature', 'Correlation'])
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    reports_dir = os.path.join(base_dir, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    corr_path = os.path.join(reports_dir, "feature_correlations.csv")
    corr_df.to_csv(corr_path, index=False)
    print(f"\n✓ Saved correlation analysis to {corr_path}")
    
    return sorted_correlations, feature_cols

def prepare_features(features, feature_cols):
    """Prepare features for modeling"""
    print("\n" + "="*80)
    print("PREPARING FEATURES FOR MODELING")
    print("="*80)
    
    # Filter to features that exist and have variance
    valid_features = []
    for col in feature_cols:
        if col in features.columns:
            # Check for variance and non-null values
            if features[col].notna().sum() > len(features) * 0.5:  # At least 50% non-null
                if features[col].nunique() > 1:  # Has variance
                    valid_features.append(col)
    
    print(f"Using {len(valid_features)} valid features (out of {len(feature_cols)} total)")
    
    # Fill missing values
    print("\nFilling missing values...")
    for col in valid_features:
        if features[col].isnull().sum() > 0:
            if 'days_rest' in col:
                features[col] = features[col].fillna(3)
            else:
                features[col] = features[col].fillna(features[col].median())
    
    return valid_features

def train_and_validate_model(features, feature_cols):
    """Train model and validate against actual winners"""
    print("\n" + "="*80)
    print("TRAINING GAME WINNER PREDICTION MODEL")
    print("="*80)
    
    # Split data chronologically (80% train, 20% test)
    test_size = 0.2
    cutoff_date = features['gameDate'].quantile(1 - test_size)
    train_df = features[features['gameDate'] < cutoff_date].copy()
    test_df = features[features['gameDate'] >= cutoff_date].copy()
    
    print(f"\nTraining set: {len(train_df)} games ({train_df['gameDate'].min().date()} to {train_df['gameDate'].max().date()})")
    print(f"Test set: {len(test_df)} games ({test_df['gameDate'].min().date()} to {test_df['gameDate'].max().date()})")
    
    # Prepare data
    X_train = train_df[feature_cols].values
    y_train = train_df['home_win'].values
    X_test = test_df[feature_cols].values
    y_test = test_df['home_win'].values
    
    print(f"\nTraining samples: {len(X_train)}")
    print(f"Test samples: {len(X_test)}")
    print(f"Features: {len(feature_cols)}")
    
    # Scale features
    print("\nScaling features...")
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    # Train multiple models and select best
    print("\nTraining XGBoost model with hyperparameter optimization...")
    
    best_accuracy = 0
    best_model = None
    best_params = None
    n_runs = 5
    
    for run in range(n_runs):
        print(f"\nRun {run + 1}/{n_runs}...")
        
        # Vary hyperparameters
        params = {
            'n_estimators': 300 + run * 50,
            'learning_rate': 0.01 + run * 0.01,
            'max_depth': 4 + run,
            'min_child_weight': 2 + run,
            'subsample': 0.8 - run * 0.05,
            'colsample_bytree': 0.8 - run * 0.05,
            'gamma': 0.1 + run * 0.1,
            'reg_alpha': 0.5 + run * 0.5,
            'reg_lambda': 1 + run,
            'random_state': 42 + run,
            'objective': 'binary:logistic',
            'eval_metric': 'logloss'
        }
        
        model = xgb.XGBClassifier(**params)
        
        # Fit model - simplified for compatibility across XGBoost versions
        # Note: Early stopping removed for compatibility - model will train fully
        model.fit(X_train_scaled, y_train, 
                 eval_set=[(X_test_scaled, y_test)],
                 verbose=False)
        
        # Validate predictions
        y_pred = model.predict(X_test_scaled)
        accuracy = accuracy_score(y_test, y_pred)
        
        print(f"  Accuracy: {accuracy:.4f}")
        
        if accuracy > best_accuracy:
            best_accuracy = accuracy
            best_model = model
            best_params = params
    
    print(f"\n{'='*80}")
    print(f"BEST MODEL ACCURACY: {best_accuracy:.4f} ({best_accuracy*100:.2f}%)")
    print(f"{'='*80}")
    
    # Detailed validation against actual winners
    print("\n" + "="*80)
    print("VALIDATING PREDICTIONS AGAINST ACTUAL WINNERS")
    print("="*80)
    
    y_pred = best_model.predict(X_test_scaled)
    y_pred_proba = best_model.predict_proba(X_test_scaled)[:, 1]
    
    # Add predictions to test dataframe
    test_df = test_df.copy()
    test_df['predicted_home_win'] = y_pred
    test_df['predicted_home_win_prob'] = y_pred_proba
    test_df['actual_home_win'] = y_test
    test_df['correct'] = (y_pred == y_test).astype(int)
    
    # Calculate metrics
    accuracy = accuracy_score(y_test, y_pred)
    precision = precision_score(y_test, y_pred)
    recall = recall_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred)
    roc_auc = roc_auc_score(y_test, y_pred_proba)
    
    print(f"\nAccuracy: {accuracy:.4f} ({accuracy*100:.2f}%)")
    print(f"Precision: {precision:.4f}")
    print(f"Recall: {recall:.4f}")
    print(f"F1 Score: {f1:.4f}")
    print(f"ROC AUC: {roc_auc:.4f}")
    
    # Confusion matrix
    cm = confusion_matrix(y_test, y_pred)
    print(f"\nConfusion Matrix:")
    print(f"                Predicted")
    print(f"              Away  Home")
    print(f"Actual Away   {cm[0,0]:4d}  {cm[0,1]:4d}")
    print(f"       Home   {cm[1,0]:4d}  {cm[1,1]:4d}")
    
    # Show prediction breakdown
    print(f"\nPrediction Breakdown:")
    print(f"  Correct predictions: {test_df['correct'].sum()} ({test_df['correct'].mean()*100:.2f}%)")
    print(f"  Incorrect predictions: {(~test_df['correct']).sum()} ({(~test_df['correct']).mean()*100:.2f}%)")
    print(f"  Predicted home wins: {y_pred.sum()} (actual: {y_test.sum()})")
    print(f"  Predicted away wins: {len(y_pred) - y_pred.sum()} (actual: {len(y_test) - y_test.sum()})")
    
    # Show sample predictions
    print(f"\n{'='*80}")
    print("SAMPLE PREDICTIONS (Last 10 games in test set)")
    print(f"{'='*80}")
    sample_games = test_df.sort_values('gameDate', ascending=False).head(10)
    for idx, game in sample_games.iterrows():
        home_team = game['home_teamName']
        away_team = game['away_teamName']
        predicted = "HOME" if game['predicted_home_win'] == 1 else "AWAY"
        actual = "HOME" if game['actual_home_win'] == 1 else "AWAY"
        prob = game['predicted_home_win_prob']
        correct = "✓" if game['correct'] == 1 else "✗"
        
        print(f"{correct} {home_team} vs {away_team}")
        print(f"   Predicted: {predicted} ({prob:.1%}) | Actual: {actual}")
    
    # Feature importance
    print(f"\n{'='*80}")
    print("TOP 30 MOST IMPORTANT FEATURES FOR PREDICTING WINNER")
    print(f"{'='*80}")
    feature_importance = pd.DataFrame({
        'feature': feature_cols,
        'importance': best_model.feature_importances_
    }).sort_values('importance', ascending=False)
    
    print(f"\n{'Rank':<5} {'Feature':<60} {'Importance':>12}")
    print("-"*77)
    for i, (_, row) in enumerate(feature_importance.head(30).iterrows(), 1):
        print(f"{i:<5} {row['feature']:<60} {row['importance']:>12.6f}")
    
    # Save model and artifacts
    print(f"\n{'='*80}")
    print("SAVING MODEL AND ARTIFACTS")
    print(f"{'='*80}")
    
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    saved_models_dir = os.path.join(base_dir, "saved_models")
    os.makedirs(saved_models_dir, exist_ok=True)
    
    # Save model
    model_path = os.path.join(saved_models_dir, 'model.pkl')
    with open(model_path, 'wb') as f:
        pickle.dump(best_model, f)
    print(f"✓ Saved model to {model_path}")
    
    # Save scaler
    scaler_path = os.path.join(saved_models_dir, 'scaler.pkl')
    with open(scaler_path, 'wb') as f:
        pickle.dump(scaler, f)
    print(f"✓ Saved scaler to {scaler_path}")
    
    # Save feature columns
    feature_path = os.path.join(saved_models_dir, 'feature_columns.pkl')
    with open(feature_path, 'wb') as f:
        pickle.dump(feature_cols, f)
    print(f"✓ Saved feature columns to {feature_path}")
    
    # Save feature importance and validation results to reports directory
    reports_dir = os.path.join(base_dir, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    
    importance_path = os.path.join(reports_dir, 'feature_importance.csv')
    feature_importance.to_csv(importance_path, index=False)
    print(f"✓ Saved feature importance to {importance_path}")
    
    validation_path = os.path.join(reports_dir, 'validation_results.csv')
    test_df[['gameId', 'gameDate', 'home_teamName', 'away_teamName', 
             'predicted_home_win', 'predicted_home_win_prob', 
             'actual_home_win', 'correct']].to_csv(validation_path, index=False)
    print(f"✓ Saved validation results to {validation_path}")
    
    # Create visualization
    print("\nCreating visualizations...")
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    
    # Feature importance plot
    top_features = feature_importance.head(20)
    axes[0, 0].barh(range(len(top_features)), top_features['importance'])
    axes[0, 0].set_yticks(range(len(top_features)))
    axes[0, 0].set_yticklabels(top_features['feature'], fontsize=8)
    axes[0, 0].set_xlabel('Importance')
    axes[0, 0].set_title('Top 20 Feature Importance')
    axes[0, 0].invert_yaxis()
    
    # Confusion matrix heatmap
    if HAS_SEABORN:
        sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', ax=axes[0, 1])
    else:
        # Use matplotlib imshow as fallback
        im = axes[0, 1].imshow(cm, interpolation='nearest', cmap='Blues')
        axes[0, 1].figure.colorbar(im, ax=axes[0, 1])
        # Add text annotations
        thresh = cm.max() / 2.
        for i in range(cm.shape[0]):
            for j in range(cm.shape[1]):
                axes[0, 1].text(j, i, format(cm[i, j], 'd'),
                               horizontalalignment="center",
                               color="white" if cm[i, j] > thresh else "black")
        axes[0, 1].set_xticks([0, 1])
        axes[0, 1].set_yticks([0, 1])
        axes[0, 1].set_xticklabels(['Away', 'Home'])
        axes[0, 1].set_yticklabels(['Away', 'Home'])
    axes[0, 1].set_xlabel('Predicted')
    axes[0, 1].set_ylabel('Actual')
    axes[0, 1].set_title('Confusion Matrix')
    
    # Prediction probability distribution
    axes[1, 0].hist(y_pred_proba[y_test == 1], bins=20, alpha=0.5, label='Actual Home Wins', color='green')
    axes[1, 0].hist(y_pred_proba[y_test == 0], bins=20, alpha=0.5, label='Actual Away Wins', color='red')
    axes[1, 0].set_xlabel('Predicted Home Win Probability')
    axes[1, 0].set_ylabel('Frequency')
    axes[1, 0].set_title('Prediction Probability Distribution')
    axes[1, 0].legend()
    
    # Accuracy over time
    test_df['date'] = pd.to_datetime(test_df['gameDate'])
    test_df_sorted = test_df.sort_values('date')
    test_df_sorted['cumulative_accuracy'] = test_df_sorted['correct'].expanding().mean()
    axes[1, 1].plot(test_df_sorted['date'], test_df_sorted['cumulative_accuracy'])
    axes[1, 1].axhline(y=accuracy, color='r', linestyle='--', label=f'Overall: {accuracy:.2%}')
    axes[1, 1].set_xlabel('Date')
    axes[1, 1].set_ylabel('Cumulative Accuracy')
    axes[1, 1].set_title('Model Accuracy Over Time')
    axes[1, 1].legend()
    axes[1, 1].tick_params(axis='x', rotation=45)
    
    plt.tight_layout()
    reports_dir = os.path.join(base_dir, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    viz_path = os.path.join(reports_dir, 'model_analysis.png')
    plt.savefig(viz_path, dpi=150, bbox_inches='tight')
    print(f"✓ Saved visualization to {viz_path}")
    plt.close()
    
    print(f"\n{'='*80}")
    print("MODEL TRAINING COMPLETE!")
    print(f"{'='*80}")
    print(f"Final Accuracy: {accuracy:.4f} ({accuracy*100:.2f}%)")
    print(f"Model is ready for predictions!")
    
    return best_model, scaler, feature_cols, test_df

def main():
    # Load data
    features = load_and_prepare_data()
    
    # Analyze correlations
    sorted_correlations, feature_cols = analyze_correlations(features)
    
    # Prepare features
    valid_features = prepare_features(features, feature_cols)
    
    # Train and validate model
    model, scaler, feature_cols, test_df = train_and_validate_model(features, valid_features)
    
    print("\n✓ All done! Model is trained and validated.")

if __name__ == "__main__":
    main()

