"""Generate the books and movies slides with python -m analysis.plot_presentation_images."""
from analysis import plot_centroid_intervals as p
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


def render_topic(topic, curves, output):
    models = ('gemma', 'ministral', 'qwen')
    kinds = (*p.MODES, 'difference')
    fig=plt.figure(figsize=(20,11.25),facecolor='white')
    def label(x,y,s,size,**kwargs):
        fig.text(x,y,s,fontsize=size,color=kwargs.pop('color','#1b3144'),**kwargs)
    label(.025,.926,f'{topic.title()}  |  Does repeating the persona prompt change the response?',28,weight='bold')
    label(.026,.874,'Cosine similarity to baseline across 10 conversation turns',17)
    for j,persona in enumerate(p.COLORS):
        label(.014,.683-j*.202,persona,15,color=p.COLORS[persona],va='center',weight='bold')
    for m,model in enumerate(models):
        gx=.093+m*.304
        label(gx+.143,.808,model.title(),21,ha='center',weight='bold')
        fig.add_artist(Line2D([gx,gx+.285],[.796,.796],transform=fig.transFigure,color='#8193a1',lw=1))
        for k,kind in enumerate(kinds):
            x=gx+k*.099
            label(x+.044,.762,['Every turn','Once','Difference'][k],14,ha='center',weight='bold' if k==2 else 'normal')
            turns, model_curves = curves[topic, model]
            series = model_curves[kind]
            for j,(persona,color) in enumerate(p.COLORS.items()):
                center,lo,hi=series[persona]
                ax=fig.add_axes([x,.572-j*.202,.087,.166])
                ax.set_facecolor('#eaf1f6' if k==2 else '#f6f8fa')
                ax.fill_between(turns,lo,hi,color=color,alpha=.22,linewidth=0)
                ax.axhline(0 if k==2 else 1,ls=':',lw=1.1,color='#40586b')
                ax.plot(turns,center,color=color,lw=1.7,marker='o',ms=2.8)
                ax.set(xlim=(.7,10.3),ylim=(-1.04,1.04) if k==2 else (-.02,1.04),xticks=[1,5,10],yticks=[-1,0,1] if k==2 else [0,.5,1])
                ax.tick_params(axis='y',labelleft=k!=1,labelsize=8,length=0,pad=1)
                ax.tick_params(axis='x',labelbottom=j==2,labelsize=10,length=0,pad=3)
                ax.spines[:].set_visible(False)
    label(.535,.111,'Conversation turn',14,ha='center')
    label(.025,.065,'Difference = every turn minus once. Above zero, repeating the prompt produced responses closer to baseline. Below zero, prepending once did.',14)
    label(.025,.032,'Shading shows exploratory pointwise 95% bootstrap intervals from five matched runs.',12,color='#506477')
    file = output / f'{topic}__prompt_mode_comparison.png'
    fig.savefig(file,dpi=200)
    plt.close(fig)


def main():
    topics = ('books', 'movies')
    curves = {(topic, model): (turns, series)
              for topic, model, turns, series in p.iter_interval_curves() if topic in topics}
    output = p.ROOT / 'analysis_outputs' / 'Presentation Images'
    output.mkdir(parents=True, exist_ok=True)
    for topic in topics:
        render_topic(topic, curves, output)


if __name__ == '__main__':
    main()
